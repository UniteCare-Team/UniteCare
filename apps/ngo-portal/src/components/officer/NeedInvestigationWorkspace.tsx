'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  Camera,
  Check,
  CheckCircle2,
  Copy,
  Download,
  Eye,
  FileEdit,
  FileText,
  History,
  Layers,
  Link2,
  Loader2,
  Lock,
  MapPin,
  MessageSquareWarning,
  PhoneCall,
  Sparkles,
  UserCheck,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovedNeedListItem,
  type AssessmentGroupListItem,
  type ContactChannel,
  type ContactOutcome,
  type ContactTargetRole,
  type FieldSubmissionDetail,
  type FieldSubmissionListItem,
  type NeedCategory,
  type NeedUrgency,
  type SubmissionAttachmentMetadata,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import { WorkflowStepper, type InvestigationTabKey } from './WorkflowStepper';
import {
  FieldSubmissionFormFields,
  type FieldSubmissionFormValues,
} from './FieldSubmissionFormFields';
import {
  DomainVerificationTab,
  DuplicateReviewTab,
} from './InvestigationDomainAndDuplicateTabs';
import { MultilingualTranslationPanel } from './MultilingualTranslationPanel';
import {
  CATEGORY_LABELS,
  CONTACT_CHANNEL_LABELS,
  CONTACT_OUTCOME_LABELS,
  CONTACT_ROLE_LABELS,
  SUBMISSION_STATUS_LABELS,
  SUBMISSION_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  VERIFICATION_STATE_LABELS,
  VERIFICATION_STATE_STYLES,
  formatActionLabel,
  formatFileSize,
  getUnderstandingStateBadge,
  formatOfficerDateTime,
  formatRoleLabel,
  isSafeImagePreview,
  isSafePdfPreview,
} from './officer-utils';

export interface NeedInvestigationWorkspaceProps {
  submission: FieldSubmissionDetail;
  activeTab: InvestigationTabKey;
  onTabChange: (tab: InvestigationTabKey) => void;
  onUpdated: (updated: FieldSubmissionDetail) => void;
}

export function NeedInvestigationWorkspace({
  submission,
  activeTab,
  onTabChange,
  onUpdated,
}: NeedInvestigationWorkspaceProps) {
  const router = useRouter();
  const { refreshCounts } = useOfficerWorkspace();

  const [busy, setBusy] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [reviewNotes, setReviewNotes] = useState(submission.review_notes || '');
  const [previewAttachment, setPreviewAttachment] =
    useState<SubmissionAttachmentMetadata | null>(null);

  // Action Modals
  const [activeModal, setActiveModal] = useState<
    null | 'clarification' | 'duplicate' | 'reject' | 'group' | 'link_need'
  >(null);
  const [reasonText, setReasonText] = useState('');
  const [candidateSubmissions, setCandidateSubmissions] = useState<FieldSubmissionListItem[]>([]);
  const [selectedOriginalId, setSelectedOriginalId] = useState('');
  const [groups, setGroups] = useState<AssessmentGroupListItem[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState('');
  const [newGroupTitle, setNewGroupTitle] = useState('');
  const [existingNeeds, setExistingNeeds] = useState<ApprovedNeedListItem[]>([]);
  const [selectedNeedId, setSelectedNeedId] = useState('');
  const [linkIsFollowUp, setLinkIsFollowUp] = useState(true);

  // Contact Log & Private Contact State
  const [contactTargetRole, setContactTargetRole] = useState<ContactTargetRole>(
    'beneficiary_representative'
  );
  const [contactChannel, setContactChannel] = useState<ContactChannel>('phone_call');
  const [contactOutcome, setContactOutcome] = useState<ContactOutcome>('verified');
  const [contactedLabel, setContactedLabel] = useState('');
  const [contactNotes, setContactNotes] = useState('');
  const [contactSaving, setContactSaving] = useState(false);

  // Private contact info editor
  const [benName, setBenName] = useState(submission.beneficiary_contact_name || '');
  const [benPhone, setBenPhone] = useState(submission.beneficiary_contact_phone || '');
  const [benEmail, setBenEmail] = useState(submission.beneficiary_contact_email || '');

  // AI Field Decision edits
  const [aiEditValues, setAiEditValues] = useState<Record<string, string>>({});

  // Reporter Provenance & Unified Field Submission Edit Form
  const buildFormValuesFromSubmission = (sub: FieldSubmissionDetail): FieldSubmissionFormValues => ({
    title: sub.title || '',
    description: sub.description || '',
    branch_id: sub.branch_id || '',
    locality: sub.locality || '',
    pin_code: sub.pin_code || '',
    ward_or_gp: sub.ward_or_gp || '',
    landmark: sub.landmark || '',
    city: sub.city || '',
    district: sub.district || '',
    state_province: sub.state_province || '',
    address_line: sub.address_line || '',
    urgency: (sub.urgency || 'medium') as NeedUrgency,
    category: (sub.category || 'other') as NeedCategory,
    affected_families_count:
      sub.affected_families_count != null ? String(sub.affected_families_count) : '',
    affected_people_count:
      sub.affected_people_count != null ? String(sub.affected_people_count) : '',
    source_of_information: sub.source_of_information || '',
    additional_notes: sub.additional_notes || '',
  });
  const [editingFieldDetails, setEditingFieldDetails] = useState(false);
  const [showOriginalSnapshot, setShowOriginalSnapshot] = useState(false);
  const [correctionReason, setCorrectionReason] = useState('');
  const [editFormValues, setEditFormValues] = useState<FieldSubmissionFormValues>(() =>
    buildFormValuesFromSubmission(submission)
  );

  const prepopulatedFields = new Set<string>(
    submission.original_submission_snapshot
      ? Object.entries(submission.original_submission_snapshot)
          .filter(([, val]) => val !== null && val !== undefined && String(val).trim() !== '')
          .map(([k]) => k)
      : []
  );

  useEffect(() => {
    setReviewNotes(submission.review_notes || '');
    setBenName(submission.beneficiary_contact_name || '');
    setBenPhone(submission.beneficiary_contact_phone || '');
    setBenEmail(submission.beneficiary_contact_email || '');
    setEditFormValues({
      title: submission.title || '',
      description: submission.description || '',
      branch_id: submission.branch_id || '',
      locality: submission.locality || '',
      pin_code: submission.pin_code || '',
      ward_or_gp: submission.ward_or_gp || '',
      landmark: submission.landmark || '',
      city: submission.city || '',
      district: submission.district || '',
      state_province: submission.state_province || '',
      address_line: submission.address_line || '',
      urgency: (submission.urgency || 'medium') as NeedUrgency,
      category: (submission.category || 'other') as NeedCategory,
      affected_families_count:
        submission.affected_families_count != null
          ? String(submission.affected_families_count)
          : '',
      affected_people_count:
        submission.affected_people_count != null ? String(submission.affected_people_count) : '',
      source_of_information: submission.source_of_information || '',
      additional_notes: submission.additional_notes || '',
    });
    setEditingFieldDetails(false);
    setCorrectionReason('');
    setActionMsg(null);
    setActionErr(null);
  }, [
    submission.id,
    submission.title,
    submission.description,
    submission.branch_id,
    submission.locality,
    submission.pin_code,
    submission.ward_or_gp,
    submission.landmark,
    submission.city,
    submission.district,
    submission.state_province,
    submission.address_line,
    submission.urgency,
    submission.category,
    submission.affected_families_count,
    submission.affected_people_count,
    submission.source_of_information,
    submission.additional_notes,
    submission.review_notes,
    submission.beneficiary_contact_name,
    submission.beneficiary_contact_phone,
    submission.beneficiary_contact_email,
  ]);

  const handleStartReview = async () => {
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.needsOfficer.startSubmissionReview(submission.id, {
        review_notes: reviewNotes.trim() || undefined,
      });
      onUpdated(updated);
      setActionMsg('Submission marked Under Review.');
      await refreshCounts();
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Could not mark submission under review.'));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveNotes = async () => {
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.needsOfficer.updateSubmissionNotes(submission.id, {
        review_notes: reviewNotes,
      });
      onUpdated(updated);
      setActionMsg('Review notes saved.');
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Could not save review notes.'));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveFieldCorrection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!correctionReason.trim() || correctionReason.trim().length < 3) {
      setActionErr('Please enter a brief reason (min 3 characters) for updating field submission details.');
      return;
    }
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.needsOfficer.correctSubmission(submission.id, {
        title: editFormValues.title.trim(),
        description: editFormValues.description.trim(),
        locality: editFormValues.locality.trim() || null,
        pin_code: editFormValues.pin_code.trim() || null,
        ward_or_gp: editFormValues.ward_or_gp.trim() || null,
        landmark: editFormValues.landmark.trim() || null,
        city: editFormValues.city.trim(),
        district: editFormValues.district.trim() || null,
        state_province: editFormValues.state_province.trim(),
        address_line: editFormValues.address_line.trim() || null,
        category: editFormValues.category,
        urgency: editFormValues.urgency,
        affected_families_count: editFormValues.affected_families_count.trim()
          ? Number(editFormValues.affected_families_count)
          : null,
        affected_people_count: editFormValues.affected_people_count.trim()
          ? Number(editFormValues.affected_people_count)
          : null,
        source_of_information: editFormValues.source_of_information.trim() || null,
        additional_notes: editFormValues.additional_notes.trim() || null,
        correction_reason: correctionReason.trim(),
      });
      onUpdated(updated);
      setEditingFieldDetails(false);
      setCorrectionReason('');
      setActionMsg('Field Submission details updated while preserving the immutable original snapshot.');
      await refreshCounts();
    } catch (err) {
      setActionErr(
        getSafeUserErrorMessage(err, 'Could not update field submission details.')
      );
    } finally {
      setBusy(false);
    }
  };

  const handleAiDecision = async (
    fieldKey: string,
    status: 'accepted' | 'edited' | 'rejected',
    rawVal: unknown
  ) => {
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const editedText = aiEditValues[fieldKey];
      const humanVal =
        status === 'edited'
          ? editedText ?? String(rawVal ?? '')
          : status === 'accepted'
          ? rawVal
          : null;
      const updated = await apiClient.needsOfficer.updateSubmissionVerification(submission.id, {
        ai_field_decisions: {
          [fieldKey]: {
            status,
            human_value: humanVal,
          },
        },
      });
      onUpdated(updated);
      setActionMsg(`Recorded human review (${status}) for AI-suggested field "${fieldKey}".`);
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Unable to record AI suggestion review.'));
    } finally {
      setBusy(false);
    }
  };

  const handleRunUnderstanding = async (
    attachmentId?: string | null,
    documentKind: 'field_report' | 'ngo_document' = 'field_report'
  ) => {
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.needsOfficer.understandSubmission(submission.id, {
        attachment_id: attachmentId || undefined,
        document_kind: documentKind,
      });
      onUpdated(updated);
      const badge = getUnderstandingStateBadge({
        state: updated.ai_understanding_state,
        stale: updated.ai_understanding_stale,
      });
      setActionMsg(
        `Document & report understanding evaluated: ${badge.label}. Original source remains untouched.`
      );
    } catch (err) {
      setActionErr(
        getSafeUserErrorMessage(
          err,
          'Unable to run document/report understanding. Manual review workflows remain available.'
        )
      );
    } finally {
      setBusy(false);
    }
  };

  const handleSavePrivateContact = async (e: React.FormEvent) => {
    e.preventDefault();
    setContactSaving(true);
    setActionErr(null);
    try {
      const updated = await apiClient.needsOfficer.updateSubmissionVerification(submission.id, {
        beneficiary_contact_name: benName.trim() || null,
        beneficiary_contact_phone: benPhone.trim() || null,
        beneficiary_contact_email: benEmail.trim() || null,
      });
      onUpdated(updated);
      setActionMsg('Private NGO contact record updated.');
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Could not update private contact details.'));
    } finally {
      setContactSaving(false);
    }
  };

  const handleAddContactLog = async (e: React.FormEvent) => {
    e.preventDefault();
    if (contactNotes.trim().length < 3) {
      setActionErr('Enter at least 3 characters summarizing the contact attempt.');
      return;
    }
    setContactSaving(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.needsOfficer.addSubmissionContactLog(submission.id, {
        contact_target_role: contactTargetRole,
        contact_channel: contactChannel,
        contact_outcome: contactOutcome,
        contacted_person_label: contactedLabel.trim() || undefined,
        summary_notes: contactNotes.trim(),
      });
      onUpdated(updated);
      setContactNotes('');
      setContactedLabel('');
      setActionMsg('Contact verification log added.');
      await refreshCounts();
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Could not log verification contact.'));
    } finally {
      setContactSaving(false);
    }
  };

  const openModal = async (
    modal: 'clarification' | 'duplicate' | 'reject' | 'group' | 'link_need'
  ) => {
    setReasonText('');
    setActionErr(null);
    setActiveModal(modal);
    try {
      if (modal === 'duplicate') {
        const res = await apiClient.needsOfficer.listSubmissions({ limit: 50 });
        const others = res.items.filter((s) => s.id !== submission.id);
        setCandidateSubmissions(others);
        setSelectedOriginalId(others[0]?.id || '');
      } else if (modal === 'group') {
        const res = await apiClient.needsOfficer.listGroups({ limit: 50 });
        setGroups(res.items);
        setSelectedGroupId(res.items[0]?.id || '');
        setNewGroupTitle('');
      } else if (modal === 'link_need') {
        const [approved, drafts] = await Promise.all([
          apiClient.needsOfficer.listApproved({ limit: 50 }),
          apiClient.needsOfficer.listDrafts({ limit: 50 }),
        ]);
        const merged: ApprovedNeedListItem[] = [
          ...approved.items,
          ...drafts.items.map((d) => ({
            id: d.id,
            title: `${d.title} (Draft)`,
            category: d.category,
            urgency: d.urgency,
            branch_id: d.branch_id,
            branch_name: d.branch_name,
            locality: d.locality,
            city: d.city,
            state_province: d.state_province,
            operational_need_status: 'open' as const,
            follow_up_submissions_count: 0,
            need_detail_route: `/officer/drafts/${d.id}`,
          })),
        ];
        setExistingNeeds(merged);
        setSelectedNeedId(merged[0]?.id || '');
      }
    } catch {
      // non-fatal
    }
  };

  const handleModalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      if (activeModal === 'clarification') {
        const updated = await apiClient.needsOfficer.requestClarification(submission.id, {
          reason: reasonText.trim(),
        });
        onUpdated(updated);
        setActionMsg('Clarification requested from submitter.');
      } else if (activeModal === 'duplicate') {
        const updated = await apiClient.needsOfficer.markDuplicate(submission.id, {
          original_submission_id: selectedOriginalId,
          reason: reasonText.trim(),
        });
        onUpdated(updated);
        setActionMsg('Submission marked as duplicate and linked to original record.');
      } else if (activeModal === 'reject') {
        const updated = await apiClient.needsOfficer.rejectSubmission(submission.id, {
          reason: reasonText.trim(),
        });
        onUpdated(updated);
        setActionMsg('Submission rejected.');
      } else if (activeModal === 'group') {
        if (newGroupTitle.trim()) {
          await apiClient.needsOfficer.createGroup({
            title: newGroupTitle.trim(),
            locality: submission.locality || submission.city || undefined,
            branch_id: submission.branch_id || undefined,
            submission_ids: [submission.id],
          });
          setActionMsg('Created new Assessment Group with this submission.');
        } else if (selectedGroupId) {
          await apiClient.needsOfficer.addSubmissionToGroup(selectedGroupId, {
            submission_id: submission.id,
            relation_type: 'supporting',
          });
          setActionMsg('Added submission to Assessment Group.');
        }
        const refreshed = await apiClient.needsOfficer.getSubmission(submission.id);
        onUpdated(refreshed);
      } else if (activeModal === 'link_need') {
        const updated = await apiClient.needsOfficer.linkSubmissionToNeed(submission.id, {
          need_id: selectedNeedId,
          is_follow_up: linkIsFollowUp,
          notes: reasonText.trim() || undefined,
        });
        onUpdated(updated);
        setActionMsg('Submission linked to existing Need.');
      }
      setActiveModal(null);
      await refreshCounts();
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Action could not be completed.'));
    } finally {
      setBusy(false);
    }
  };

  const formDocs = submission.attachments.filter(
    (a) => a.attachment_kind === 'form_document' || a.attachment_kind === 'supporting_document'
  );
  const photos = submission.attachments.filter((a) => a.attachment_kind === 'photograph');
  const geoPhotos = submission.attachments.filter(
    (a) => a.attachment_kind === 'geo_tagged_photograph'
  );
  const aiDecisions = submission.domain_verification_data?.ai_field_decisions || {};
  const verificationState = submission.verification_state || 'unverified';
  const contactLogs = submission.contact_verification_logs || [];
  const dupCount = submission.duplicate_candidates?.length || 0;

  const locationSummary = [
    submission.locality,
    submission.city,
    submission.state_province,
    submission.pin_code ? `PIN ${submission.pin_code}` : null,
  ]
    .filter(Boolean)
    .join(', ');

  return (
    <section
      data-testid="officer-investigation-workspace"
      className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden space-y-4 p-4"
    >
      {/* Clear Action-Oriented Header */}
      <div
        data-testid="officer-submission-summary-header"
        className="space-y-2.5 pb-3 border-b border-slate-100"
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-0.5">
            <p className="text-[11px] font-semibold text-teal-700">
              {submission.beneficiary_alias || `Ref #${submission.id.slice(0, 8).toUpperCase()}`} •{' '}
              {CATEGORY_LABELS[(submission.category || 'other') as keyof typeof CATEGORY_LABELS]}
            </p>
            <h2 className="text-base font-bold text-slate-900">{submission.title}</h2>
            <p className="text-[11px] text-slate-600">
              {locationSummary || 'Location pending'} • Reported by{' '}
              <span className="font-medium text-slate-800">{submission.submitter_name}</span>
            </p>
          </div>
          <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
            <Lock className="w-3 h-3" /> Private NGO Evidence
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span
            className={`px-2 py-0.5 rounded-full border font-semibold ${SUBMISSION_STATUS_STYLES[submission.status]}`}
          >
            {SUBMISSION_STATUS_LABELS[submission.status]}
          </span>
          <span
            className={`px-2 py-0.5 rounded-full border font-semibold ${URGENCY_STYLES[submission.urgency]}`}
          >
            {URGENCY_LABELS[submission.urgency]} Urgency
          </span>
          <span
            className={`px-2 py-0.5 rounded-full border font-semibold ${VERIFICATION_STATE_STYLES[verificationState]}`}
          >
            {VERIFICATION_STATE_LABELS[verificationState]}
          </span>
        </div>
      </div>

      {/* Feedback */}
      {actionMsg && (
        <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{actionMsg}</span>
        </div>
      )}
      {actionErr && (
        <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{actionErr}</span>
        </div>
      )}

      {/* Primary Next Step + Organized Secondary Actions (preserves all capabilities & test IDs) */}
      <div className="space-y-2 border-b border-slate-200 pb-3">
        <div
          data-testid="officer-primary-actions-bar"
          className="flex flex-wrap items-center gap-2"
        >
          {submission.status === 'submitted' && (
            <button
              type="button"
              disabled={busy}
              onClick={handleStartReview}
              data-testid="action-start-review"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Mark Under Review
            </button>
          )}
          {submission.status === 'clarification_required' && (
            <button
              type="button"
              disabled={busy}
              onClick={handleStartReview}
              data-testid="action-start-review"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Resume Review
            </button>
          )}
          {submission.linked_need_id ? (
            <button
              type="button"
              onClick={() => router.push(`/officer/drafts/${submission.linked_need_id}`)}
              data-testid="action-create-need-draft"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <FileEdit className="w-3.5 h-3.5" />
              Continue Need Draft
            </button>
          ) : (
            <button
              type="button"
              onClick={() => router.push(`/officer/drafts/new?submissionId=${submission.id}`)}
              data-testid="action-create-need-draft"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <FileEdit className="w-3.5 h-3.5" />
              Create Need Draft
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => openModal('group')}
            data-testid="action-add-to-group"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold"
          >
            <Layers className="w-3.5 h-3.5 text-teal-600" />
            Assign to Assessment Group
          </button>
        </div>

        <details
          data-testid="officer-more-actions-disclosure"
          className="text-[11px]"
        >
          <summary className="cursor-pointer font-semibold text-slate-600 hover:text-slate-900 select-none">
            More actions (Link existing need, clarification, duplicate, reject)
          </summary>
          <div className="flex flex-wrap items-center gap-1.5 pt-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => openModal('link_need')}
              data-testid="action-link-need"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-[11px] font-semibold"
            >
              <Link2 className="w-3.5 h-3.5 text-slate-600" />
              Link to Existing Need
            </button>
            {submission.status !== 'processed' && submission.status !== 'rejected' && (
              <>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => openModal('clarification')}
                  data-testid="action-request-clarification"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 text-[11px] font-semibold"
                >
                  <MessageSquareWarning className="w-3.5 h-3.5" />
                  Request Clarification
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => openModal('duplicate')}
                  data-testid="action-mark-duplicate"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold"
                >
                  <Copy className="w-3.5 h-3.5" />
                  Mark Duplicate
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => openModal('reject')}
                  data-testid="action-reject-submission"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-[11px] font-semibold"
                >
                  <XCircle className="w-3.5 h-3.5" />
                  Reject
                </button>
              </>
            )}
          </div>
        </details>
      </div>

      {/* Compact Workflow Progress */}
      <WorkflowStepper
        submission={submission}
        onJumpToTab={onTabChange}
        onRequestClarification={() => openModal('clarification')}
      />

      {/* Investigation Tabs */}
      <div
        role="tablist"
        aria-label="Investigation sections"
        className="flex flex-wrap gap-1 border-b border-slate-200 pb-2"
      >
        {(
          [
            { key: 'overview', label: 'Overview', icon: FileText },
            {
              key: 'evidence',
              label: `Evidence (${submission.attachments.length})`,
              icon: Camera,
            },
            {
              key: 'contact',
              label: `Contact Log (${contactLogs.length})`,
              icon: PhoneCall,
            },
            {
              key: 'duplicates',
              label: `Duplicate Review${dupCount > 0 ? ` (${dupCount})` : ''}`,
              icon: Copy,
            },
            { key: 'verification', label: 'Domain Verification', icon: UserCheck },
            {
              key: 'audit',
              label: `Audit Timeline (${submission.audit_history.length})`,
              icon: History,
            },
          ] as { key: InvestigationTabKey; label: string; icon: React.ComponentType<{ className?: string }> }[]
        ).map((tab) => (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.key}
            data-testid={`investigation-tab-${tab.key}`}
            onClick={() => onTabChange(tab.key)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold transition-colors ${
              activeTab === tab.key
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <tab.icon className="w-3.5 h-3.5" />
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === 'overview' && (
        <div className="space-y-4 text-xs">
          {(submission.source_community_need_id || submission.intake_provenance) && (
            <div
              data-testid="submission-reporter-provenance"
              className="p-3.5 rounded-xl bg-indigo-50/90 border border-indigo-200 space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-indigo-100 border border-indigo-300 text-indigo-900 text-[10px] font-bold">
                      Accepted from Independent Field Reporter
                    </span>
                    <span className="text-[11px] font-semibold text-indigo-950">
                      Original reporter data is prepopulated and preserved separately from officer refinements.
                    </span>
                  </div>
                  <p className="text-[11px] text-indigo-900">
                    Reporter: <span className="font-semibold">{submission.submitter_name}</span>
                    {submission.original_submission_snapshot &&
                    typeof submission.original_submission_snapshot.submitted_at === 'string'
                      ? ` · Submitted ${formatOfficerDateTime(submission.original_submission_snapshot.submitted_at)}`
                      : ''}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {submission.original_submission_snapshot && (
                    <button
                      type="button"
                      data-testid="toggle-original-snapshot-btn"
                      onClick={() => setShowOriginalSnapshot((v) => !v)}
                      className="px-2.5 py-1 rounded-lg border border-indigo-300 bg-white hover:bg-indigo-100 text-indigo-900 text-[11px] font-semibold"
                    >
                      {showOriginalSnapshot ? 'Hide Original Snapshot' : 'Compare Original Snapshot'}
                    </button>
                  )}
                  {submission.source_community_need_id && (
                    <Link
                      href={`/officer/requests/${submission.source_community_need_id}`}
                      data-testid="link-source-need-request"
                      className="px-2.5 py-1 rounded-lg bg-indigo-700 hover:bg-indigo-800 text-white text-[11px] font-semibold"
                    >
                      View Need Request
                    </Link>
                  )}
                </div>
              </div>

              {showOriginalSnapshot && submission.original_submission_snapshot && (
                <div
                  data-testid="original-reporter-snapshot-panel"
                  className="p-3 rounded-lg bg-white border border-indigo-200 grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]"
                >
                  {Object.entries(submission.original_submission_snapshot)
                    .filter(([, val]) => val !== null && val !== undefined && String(val).trim() !== '')
                    .map(([k, val]) => (
                      <div key={k}>
                        <span className="text-slate-400 uppercase tracking-wider text-[10px] block">
                          {k.replace(/_/g, ' ')}
                        </span>
                        <span className="text-slate-800 font-medium break-words">
                          {typeof val === 'string' || typeof val === 'number' || typeof val === 'boolean'
                            ? String(val)
                            : JSON.stringify(val)}
                        </span>
                      </div>
                    ))}
                </div>
              )}
            </div>
          )}

          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-bold text-slate-900">Original Field Report</h3>
                {prepopulatedFields.has('description') && (
                  <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[10px] font-semibold">
                    From Reporter
                  </span>
                )}
              </div>
              {submission.status !== 'processed' && submission.status !== 'rejected' && (
                <button
                  type="button"
                  data-testid="toggle-edit-field-details-btn"
                  onClick={() => setEditingFieldDetails((v) => !v)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-[11px] font-semibold"
                >
                  <FileEdit className="w-3.5 h-3.5 text-teal-600" />
                  <span>{editingFieldDetails ? 'Close Form' : 'Edit / Complete Field Details'}</span>
                </button>
              )}
            </div>

            {editingFieldDetails ? (
              <form
                onSubmit={handleSaveFieldCorrection}
                data-testid="field-submission-edit-form"
                className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 space-y-3.5"
              >
                <p className="text-[11px] text-slate-600">
                  Complete missing operational fields or refine location and impact numbers using the
                  standard Field Submission form. Changes are audited and never overwrite the immutable
                  original reporter snapshot.
                </p>
                <FieldSubmissionFormFields
                  values={editFormValues}
                  onChange={(patch) => setEditFormValues((prev) => ({ ...prev, ...patch }))}
                  prepopulatedFields={prepopulatedFields}
                />
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Reason for Completing / Updating Details *
                  </label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    data-testid="field-correction-reason-input"
                    value={correctionReason}
                    onChange={(e) => setCorrectionReason(e.target.value)}
                    placeholder="e.g. Verified beneficiary count and completed missing landmark during intake check"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                  />
                </div>
                <div className="flex justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setEditingFieldDetails(false)}
                    className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 font-semibold"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={busy}
                    data-testid="save-field-details-btn"
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                  >
                    {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                    <span>Save Field Submission Details</span>
                  </button>
                </div>
              </form>
            ) : (
              <>
                <p className="text-slate-700 whitespace-pre-wrap leading-relaxed">
                  {submission.description}
                </p>

                <MultilingualTranslationPanel
                  submissionId={submission.id}
                  branchId={submission.branch_id || null}
                  sourceText={submission.description || ''}
                  contentKind="field_report_excerpt"
                  persistedStale={Boolean(submission.translation_stale)}
                  persistedStaleReason={submission.translation_stale_reason || null}
                />

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-100">
                  <div>
                    <span className="text-slate-400 block">Submitter</span>
                    <span className="font-semibold text-slate-800">
                      {submission.submitter_name} ({formatRoleLabel(submission.submitter_role)})
                    </span>
                    {submission.submitter_membership_ref && (
                      <span className="block text-[11px] text-slate-500">
                        Membership Ref: {submission.submitter_membership_ref}
                      </span>
                    )}
                  </div>
                  <div>
                    <span className="text-slate-400 block">NGO &amp; Branch</span>
                    <span className="font-semibold text-slate-800">
                      {submission.organization_name} — {submission.branch_name || 'Organization HQ'}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block">Date &amp; Time</span>
                    <span className="font-semibold text-slate-800">
                      {formatOfficerDateTime(submission.submitted_at)}
                    </span>
                  </div>
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-400">Source of Information</span>
                      {prepopulatedFields.has('source_of_information') && (
                        <span className="px-1 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[9px] font-semibold">
                          From Reporter
                        </span>
                      )}
                    </div>
                    <span className="font-semibold text-slate-800">
                      {submission.source_of_information || 'Not specified'}
                    </span>
                  </div>
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-400">Location &amp; Address (Private)</span>
                      {(prepopulatedFields.has('city') || prepopulatedFields.has('locality') || prepopulatedFields.has('address_line')) && (
                        <span className="px-1 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[9px] font-semibold">
                          From Reporter
                        </span>
                      )}
                    </div>
                    <span className="font-semibold text-slate-800">
                      {[
                        submission.address_line,
                        submission.locality,
                        submission.pin_code ? `PIN ${submission.pin_code}` : null,
                        submission.ward_or_gp,
                        submission.city,
                        submission.district,
                        submission.state_province,
                      ]
                        .filter(Boolean)
                        .join(', ')}
                    </span>
                  </div>
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="text-slate-400">Affected People / Families</span>
                      {(prepopulatedFields.has('affected_families_count') || prepopulatedFields.has('affected_people_count')) && (
                        <span className="px-1 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[9px] font-semibold">
                          From Reporter
                        </span>
                      )}
                    </div>
                    <span className="font-semibold text-slate-800">
                      {submission.affected_families_count != null
                        ? `${submission.affected_families_count} families`
                        : 'Families not provided'}
                      {' • '}
                      {submission.affected_people_count != null
                        ? `${submission.affected_people_count} people`
                        : 'People not provided'}
                    </span>
                  </div>
                </div>

                {submission.additional_notes && (
                  <div className="pt-3 border-t border-slate-100">
                    <div className="flex items-center gap-1.5 mb-1">
                      <span className="text-slate-400">Additional Notes</span>
                      {prepopulatedFields.has('additional_notes') && (
                        <span className="px-1 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[9px] font-semibold">
                          From Reporter
                        </span>
                      )}
                    </div>
                    <p className="text-slate-700 whitespace-pre-wrap">{submission.additional_notes}</p>
                  </div>
                )}
              </>
            )}

            {submission.clarification_request_notes && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 space-y-1">
                <p className="font-semibold text-amber-900">Clarification Requested</p>
                <p className="text-amber-800">{submission.clarification_request_notes}</p>
                {submission.clarification_response_notes && (
                  <div className="pt-2 mt-2 border-t border-amber-200">
                    <p className="font-semibold text-emerald-900">Submitter Response</p>
                    <p className="text-slate-800">{submission.clarification_response_notes}</p>
                  </div>
                )}
              </div>
            )}

            {submission.duplicate_of_submission_id && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                <p className="font-semibold text-slate-800">Linked as Duplicate</p>
                <p className="text-slate-600">
                  Original:{' '}
                  <Link
                    href={`/officer/submissions/${submission.duplicate_of_submission_id}`}
                    className="text-teal-700 underline font-medium"
                  >
                    {submission.duplicate_of_title || submission.duplicate_of_submission_id}
                  </Link>
                </p>
                {submission.duplicate_reason && (
                  <p className="text-slate-600">Reason: {submission.duplicate_reason}</p>
                )}
              </div>
            )}

            {submission.linked_need_id && (
              <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-teal-900">
                    {submission.is_follow_up ? 'Linked Follow-up Submission' : 'Linked Community Need'}
                  </p>
                  <p className="text-teal-800">
                    {submission.linked_need_title || submission.linked_need_id}
                  </p>
                </div>
                <Link
                  href={`/officer/drafts/${submission.linked_need_id}`}
                  className="text-teal-800 font-semibold underline shrink-0"
                >
                  Open Need
                </Link>
              </div>
            )}

            {submission.rejection_reason && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200">
                <p className="font-semibold text-rose-900">Rejection Reason</p>
                <p className="text-rose-800 mt-0.5">{submission.rejection_reason}</p>
              </div>
            )}

            {/* Phase 6 On-Demand Document / Field-Report Understanding Trigger */}
            <div className="pt-2 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100">
              <span className="text-[11px] text-slate-500">
                Original source report is preserved and never modified automatically by AI.
              </span>
              <button
                type="button"
                disabled={busy}
                onClick={() => handleRunUnderstanding(null, 'field_report')}
                data-testid="submission-run-understanding-btn"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-indigo-200 bg-indigo-50/70 hover:bg-indigo-100 text-indigo-900 text-[11px] font-semibold disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>
                  {submission.ai_extraction_result
                    ? 'Refresh Understanding'
                    : 'Analyze Report / Document'}
                </span>
              </button>
            </div>

            {/* AI Extraction Result — strictly displayed ONLY if real backend data exists */}
            {submission.ai_extraction_result && (() => {
              const understandingBadge = getUnderstandingStateBadge({
                state: submission.ai_understanding_state,
                stale: submission.ai_understanding_stale,
              });
              const prov = submission.ai_understanding_provenance || {};
              const missingList = Array.isArray(prov.missing_fields)
                ? (prov.missing_fields as string[])
                : [];
              const conflictList = Array.isArray(prov.conflicting_statements)
                ? (prov.conflicting_statements as string[])
                : [];
              const warningList = Array.isArray(prov.warnings)
                ? (prov.warnings as string[])
                : [];
              const visibleEntries = Object.entries(submission.ai_extraction_result).filter(
                ([key]) => !key.startsWith('_')
              );

              return (
                <div
                  data-testid="ai-suggestions-panel"
                  className="p-3.5 rounded-xl bg-indigo-50 border border-indigo-200 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-indigo-950 font-bold">
                      <Sparkles className="w-4 h-4 text-indigo-600" />
                      <span>AI-Extracted Draft Suggestions</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="px-2 py-0.5 rounded-full bg-indigo-100 border border-indigo-300 text-indigo-900 text-[10px] font-bold">
                        AI Suggested — Requires Human Review
                      </span>
                      {submission.ai_understanding_state && (
                        <span
                          data-testid="understanding-state-badge"
                          className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${understandingBadge.style}`}
                        >
                          {understandingBadge.label}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="text-[11px] text-indigo-900">
                    AI suggestions never submit, verify, approve, or modify official records. Review
                    each extracted value below beside the original source.
                  </p>

                  {submission.ai_understanding_stale && (
                    <div
                      data-testid="understanding-stale-warning"
                      className="p-2.5 rounded-lg bg-amber-100 border border-amber-300 text-[11px] text-amber-950"
                    >
                      <strong>Stale Extraction:</strong> Source report or attachments changed since
                      this extraction ran (
                      {submission.ai_understanding_stale_reason || 'source updated'}). Do not treat
                      stale values as current — refresh understanding or review manually.
                    </div>
                  )}

                  {conflictList.length > 0 && (
                    <div
                      data-testid="understanding-conflicts-box"
                      className="p-2.5 rounded-lg bg-orange-50 border border-orange-200 text-[11px] text-orange-950"
                    >
                      <p className="font-semibold mb-0.5">Conflicting Statements:</p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {conflictList.map((item, idx) => (
                          <li key={`u-conf-${idx}`}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {missingList.length > 0 && (
                    <div
                      data-testid="understanding-missing-box"
                      className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900"
                    >
                      <p className="font-semibold mb-0.5">Missing or Unstated Information:</p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {missingList.map((item, idx) => (
                          <li key={`u-miss-${idx}`}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {warningList.length > 0 && (
                    <ul className="list-disc pl-4 text-[11px] text-amber-900 space-y-0.5">
                      {warningList.map((item, idx) => (
                        <li key={`u-warn-${idx}`}>{item}</li>
                      ))}
                    </ul>
                  )}

                  <div className="space-y-2">
                    {visibleEntries.map(([key, val]) => {
                      const decision = aiDecisions[key];
                      const displayVal =
                        typeof val === 'string' || typeof val === 'number' || typeof val === 'boolean'
                          ? String(val)
                          : JSON.stringify(val);

                      return (
                        <div
                          key={key}
                          className="p-2.5 rounded-lg bg-white border border-indigo-200 space-y-1.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-slate-800 capitalize">
                              {key.replace(/_/g, ' ')}
                            </span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                                decision?.status === 'accepted' || decision?.status === 'edited'
                                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                                  : decision?.status === 'rejected'
                                  ? 'bg-rose-50 text-rose-800 border-rose-200'
                                  : 'bg-indigo-50 text-indigo-800 border-indigo-200'
                              }`}
                            >
                              {decision
                                ? `Human ${decision.status}${
                                    decision.decided_by_name ? ` (${decision.decided_by_name})` : ''
                                  }`
                                : 'AI Suggested'}
                            </span>
                          </div>
                          <p className="text-slate-700 break-words">{displayVal}</p>
                          <div className="flex flex-wrap items-center gap-1.5 pt-1">
                            <input
                              type="text"
                              value={aiEditValues[key] ?? displayVal}
                              onChange={(e) =>
                                setAiEditValues((prev) => ({ ...prev, [key]: e.target.value }))
                              }
                              aria-label={`Human edit for ${key}`}
                              className="flex-1 min-w-[140px] px-2 py-1 text-[11px] rounded border border-slate-300"
                            />
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleAiDecision(key, 'accepted', val)}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-600 text-white text-[10px] font-semibold"
                            >
                              <Check className="w-3 h-3" /> Accept
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleAiDecision(key, 'edited', val)}
                              className="px-2 py-1 rounded bg-indigo-600 text-white text-[10px] font-semibold"
                            >
                              Save Edit
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleAiDecision(key, 'rejected', val)}
                              className="px-2 py-1 rounded border border-rose-300 text-rose-700 text-[10px] font-semibold"
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })()}
          </div>

          {submission.attachments.length > 0 && (
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h4 className="font-bold text-slate-900">
                  Attached Evidence Summary ({submission.attachments.length})
                </h4>
                <button
                  type="button"
                  onClick={() => onTabChange('evidence')}
                  className="text-[11px] font-semibold text-teal-700 hover:underline"
                >
                  Inspect Evidence &amp; Metadata →
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {submission.attachments.map((att) => (
                  <button
                    key={att.id}
                    type="button"
                    onClick={() => onTabChange('evidence')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-[11px] font-medium text-slate-800"
                  >
                    <FileText className="w-3 h-3 text-teal-600" />
                    <span>{att.file_name}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Officer Review Notes */}
          <div className="pt-3 border-t border-slate-200 space-y-2">
            <label className="block font-bold text-slate-900">Officer Review Notes</label>
            <textarea
              rows={3}
              value={reviewNotes}
              onChange={(e) => setReviewNotes(e.target.value)}
              placeholder="Add verification observations or internal notes..."
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
            />
            <button
              type="button"
              disabled={busy}
              onClick={handleSaveNotes}
              className="px-3.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold disabled:opacity-50"
            >
              Save Notes
            </button>
          </div>
        </div>
      )}

      {activeTab === 'evidence' && (
        <div data-testid="evidence-tab" className="space-y-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-slate-900">
              Private Attachments ({submission.attachments.length})
            </h3>
            <span className="text-[11px] text-slate-500 flex items-center gap-1">
              <Lock className="w-3 h-3" /> Loaded on demand with NGO authorization
            </span>
          </div>

          {submission.attachments.length === 0 ? (
            <p className="text-slate-500 p-3 rounded-lg border border-slate-200 bg-slate-50">
              No forms, documents, or photographs attached to this submission.
            </p>
          ) : (
            <div className="space-y-4">
              {[
                { title: 'Uploaded Forms & Documents', icon: FileText, list: formDocs },
                { title: 'Photographs', icon: Camera, list: photos },
                { title: 'Geo-Tagged Photographs (Private)', icon: MapPin, list: geoPhotos },
              ].map(
                (section) =>
                  section.list.length > 0 && (
                    <div key={section.title} className="space-y-2">
                      <h4 className="font-semibold text-slate-700 flex items-center gap-1.5">
                        <section.icon className="w-3.5 h-3.5 text-teal-600" />
                        <span>{section.title}</span>
                      </h4>
                      <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
                        {section.list.map((att) => {
                          const canPreview =
                            isSafeImagePreview(att.mime_type) || isSafePdfPreview(att.mime_type);
                          const hasGeo =
                            att.geo_latitude != null ||
                            att.geo_longitude != null ||
                            Boolean(att.geo_location_label);

                          return (
                            <div
                              key={att.id}
                              className="p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                            >
                              <div className="min-w-0">
                                <p className="font-semibold text-slate-800 truncate">
                                  {att.file_name}
                                </p>
                                <p className="text-[11px] text-slate-500">
                                  {att.mime_type} • {formatFileSize(att.file_size_bytes)}
                                  {att.caption ? ` • ${att.caption}` : ''}
                                </p>
                                {hasGeo && (
                                  <p className="text-[11px] text-teal-700 mt-0.5">
                                    Geo metadata (supporting context, not conclusive proof):{' '}
                                    {att.geo_location_label ||
                                      `${att.geo_latitude?.toFixed(5)}, ${att.geo_longitude?.toFixed(5)}`}
                                    {att.geo_captured_at
                                      ? ` (${formatOfficerDateTime(att.geo_captured_at)})`
                                      : ''}
                                  </p>
                                )}
                              </div>
                              <div className="flex items-center gap-2 shrink-0">
                                {canPreview && (
                                  <button
                                    type="button"
                                    onClick={() => setPreviewAttachment(att)}
                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-semibold text-slate-700"
                                  >
                                    <Eye className="w-3 h-3" /> Preview
                                  </button>
                                )}
                                <a
                                  href={apiClient.needsOfficer.getAttachmentDownloadUrl(
                                    submission.id,
                                    att.id,
                                    false
                                  )}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-semibold"
                                >
                                  <Download className="w-3 h-3" /> Download
                                </a>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === 'contact' && (
        <div data-testid="contact-log-tab" className="space-y-4 text-xs">
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-slate-900">
                Beneficiary Privacy &amp; NGO-Internal Contact Record
              </span>
              <span className="text-[10px] font-semibold text-teal-700">
                Anonymized Publicly: {submission.beneficiary_alias}
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Beneficiary identities stay anonymized in queues and public Need Pool views. Record
              private verification contact details below strictly for NGO coordination.
            </p>
            <form onSubmit={handleSavePrivateContact} className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                value={benName}
                onChange={(e) => setBenName(e.target.value)}
                placeholder="Private household / rep name"
                className="px-2.5 py-1.5 rounded border border-slate-300 bg-white text-xs"
              />
              <input
                type="text"
                value={benPhone}
                onChange={(e) => setBenPhone(e.target.value)}
                placeholder="Phone number"
                className="px-2.5 py-1.5 rounded border border-slate-300 bg-white text-xs"
              />
              <div className="flex gap-1.5">
                <input
                  type="email"
                  value={benEmail}
                  onChange={(e) => setBenEmail(e.target.value)}
                  placeholder="Email (optional)"
                  className="w-full px-2.5 py-1.5 rounded border border-slate-300 bg-white text-xs"
                />
                <button
                  type="submit"
                  disabled={contactSaving}
                  className="px-2.5 py-1.5 rounded bg-slate-900 text-white text-[11px] font-semibold shrink-0"
                >
                  Save
                </button>
              </div>
            </form>
          </div>

          <form
            onSubmit={handleAddContactLog}
            className="p-3.5 rounded-xl border border-slate-200 space-y-2.5"
          >
            <h4 className="font-bold text-slate-900">Log Verification Contact</h4>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <select
                value={contactTargetRole}
                onChange={(e) => setContactTargetRole(e.target.value as ContactTargetRole)}
                aria-label="Contact target role"
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              >
                {(Object.keys(CONTACT_ROLE_LABELS) as ContactTargetRole[]).map((r) => (
                  <option key={r} value={r}>
                    {CONTACT_ROLE_LABELS[r]}
                  </option>
                ))}
              </select>
              <select
                value={contactChannel}
                onChange={(e) => setContactChannel(e.target.value as ContactChannel)}
                aria-label="Contact channel"
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              >
                {(Object.keys(CONTACT_CHANNEL_LABELS) as ContactChannel[]).map((c) => (
                  <option key={c} value={c}>
                    {CONTACT_CHANNEL_LABELS[c]}
                  </option>
                ))}
              </select>
              <select
                value={contactOutcome}
                onChange={(e) => setContactOutcome(e.target.value as ContactOutcome)}
                aria-label="Contact outcome"
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
              >
                {(Object.keys(CONTACT_OUTCOME_LABELS) as ContactOutcome[]).map((o) => (
                  <option key={o} value={o}>
                    {CONTACT_OUTCOME_LABELS[o]}
                  </option>
                ))}
              </select>
            </div>
            <input
              type="text"
              value={contactedLabel}
              onChange={(e) => setContactedLabel(e.target.value)}
              placeholder="Contacted person / clinic alias (optional)"
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
            />
            <textarea
              rows={2}
              required
              value={contactNotes}
              onChange={(e) => setContactNotes(e.target.value)}
              placeholder="Summarize what was confirmed during the call or field check..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
            />
            <button
              type="submit"
              disabled={contactSaving}
              data-testid="add-contact-log-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
            >
              {contactSaving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              <span>Add Verification Log Entry</span>
            </button>
          </form>

          <div className="space-y-2">
            <h4 className="font-bold text-slate-900">
              Recorded Contact Checks ({contactLogs.length})
            </h4>
            {contactLogs.length === 0 ? (
              <p className="text-slate-500">No verification contacts recorded yet.</p>
            ) : (
              <ul className="space-y-2">
                {contactLogs.map((log) => (
                  <li
                    key={log.id}
                    className="p-3 rounded-lg border border-slate-200 bg-white space-y-1"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        {CONTACT_ROLE_LABELS[log.contact_target_role]} •{' '}
                        {CONTACT_CHANNEL_LABELS[log.contact_channel]}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                          log.contact_outcome === 'verified'
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                            : 'bg-amber-50 text-amber-800 border-amber-200'
                        }`}
                      >
                        {CONTACT_OUTCOME_LABELS[log.contact_outcome]}
                      </span>
                    </div>
                    {log.contacted_person_label && (
                      <p className="text-[11px] text-slate-600">
                        Contact: {log.contacted_person_label}
                      </p>
                    )}
                    <p className="text-slate-700">{log.summary_notes}</p>
                    <p className="text-[10px] text-slate-400">
                      Logged by {log.actor_name} • {formatOfficerDateTime(log.created_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {activeTab === 'duplicates' && (
        <DuplicateReviewTab submission={submission} onUpdated={onUpdated} />
      )}

      {activeTab === 'verification' && (
        <DomainVerificationTab submission={submission} onUpdated={onUpdated} />
      )}

      {activeTab === 'audit' && (
        <div data-testid="audit-timeline-tab" className="space-y-3 text-xs">
          <h3 className="font-bold text-slate-900">Backend Audit Timeline</h3>
          {submission.audit_history.length === 0 ? (
            <p className="text-slate-500">No audit history recorded yet.</p>
          ) : (
            <ul className="space-y-2.5">
              {submission.audit_history.map((ev) => (
                <li key={ev.id} className="border-l-2 border-teal-500 pl-3 py-0.5 space-y-0.5">
                  <p className="font-semibold text-slate-800">{formatActionLabel(ev.action)}</p>
                  {(ev.from_status || ev.to_status) && (
                    <p className="text-[11px] text-slate-500">
                      {ev.from_status || '—'} → {ev.to_status || '—'}
                    </p>
                  )}
                  {ev.reason && <p className="text-[11px] text-slate-600">{ev.reason}</p>}
                  <p className="text-[10px] text-slate-400">
                    {ev.actor_name}
                    {ev.actor_role ? ` (${formatRoleLabel(ev.actor_role)})` : ''} •{' '}
                    {formatOfficerDateTime(ev.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Safe Private Attachment Preview Modal (never renders raw HTML or SVG) */}
      {previewAttachment && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Attachment Preview"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <span className="text-xs font-bold text-slate-900 truncate">
                {previewAttachment.file_name}
              </span>
              <button
                type="button"
                onClick={() => setPreviewAttachment(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-4 flex-1 overflow-auto bg-slate-50 flex items-center justify-center">
              {isSafeImagePreview(previewAttachment.mime_type) ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={apiClient.needsOfficer.getAttachmentDownloadUrl(
                    submission.id,
                    previewAttachment.id,
                    true
                  )}
                  alt={previewAttachment.file_name}
                  className="max-h-[70vh] object-contain rounded"
                />
              ) : isSafePdfPreview(previewAttachment.mime_type) ? (
                <iframe
                  title={previewAttachment.file_name}
                  src={apiClient.needsOfficer.getAttachmentDownloadUrl(
                    submission.id,
                    previewAttachment.id,
                    true
                  )}
                  className="w-full h-[65vh] border border-slate-200 rounded bg-white"
                />
              ) : (
                <div className="text-center space-y-2 text-xs text-slate-600 p-6">
                  <p>Inline preview is restricted to verified image and PDF formats.</p>
                  <a
                    href={apiClient.needsOfficer.getAttachmentDownloadUrl(
                      submission.id,
                      previewAttachment.id,
                      false
                    )}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-slate-900 text-white font-semibold"
                  >
                    <Download className="w-3.5 h-3.5" /> Download Safely
                  </a>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Action Modals */}
      {activeModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">
                {activeModal === 'clarification' && 'Request Clarification'}
                {activeModal === 'duplicate' && 'Mark as Duplicate'}
                {activeModal === 'reject' && 'Reject Field Submission'}
                {activeModal === 'group' && 'Add to Assessment Group'}
                {activeModal === 'link_need' && 'Link to Existing Need'}
              </h2>
              <button
                type="button"
                onClick={() => setActiveModal(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleModalSubmit} className="p-5 space-y-3.5 text-xs">
              {activeModal === 'duplicate' && (
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Original Submission *
                  </label>
                  <select
                    required
                    value={selectedOriginalId}
                    onChange={(e) => setSelectedOriginalId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                  >
                    {candidateSubmissions.length === 0 && (
                      <option value="">No other submissions available</option>
                    )}
                    {candidateSubmissions.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title} ({c.city})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {activeModal === 'group' && (
                <>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">
                      Select Existing Group
                    </label>
                    <select
                      value={selectedGroupId}
                      onChange={(e) => setSelectedGroupId(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                    >
                      <option value="">-- Choose group --</option>
                      {groups.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.title} ({g.submission_count} submissions)
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">
                      Or Create New Assessment Group Title
                    </label>
                    <input
                      type="text"
                      value={newGroupTitle}
                      onChange={(e) => setNewGroupTitle(e.target.value)}
                      placeholder="e.g. Ward 14 Food & Medical Assessment"
                      className="w-full px-3 py-2 rounded-lg border border-slate-300"
                    />
                  </div>
                </>
              )}

              {activeModal === 'link_need' && (
                <>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">
                      Existing Need *
                    </label>
                    <select
                      required
                      value={selectedNeedId}
                      onChange={(e) => setSelectedNeedId(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                    >
                      {existingNeeds.length === 0 && (
                        <option value="">No existing NGO needs available</option>
                      )}
                      {existingNeeds.map((n) => (
                        <option key={n.id} value={n.id}>
                          {n.title} ({n.city})
                        </option>
                      ))}
                    </select>
                  </div>
                  <label className="flex items-center gap-2 text-slate-700">
                    <input
                      type="checkbox"
                      checked={linkIsFollowUp}
                      onChange={(e) => setLinkIsFollowUp(e.target.checked)}
                    />
                    <span>Mark as ongoing follow-up submission</span>
                  </label>
                </>
              )}

              {activeModal !== 'group' && (
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    {activeModal === 'link_need' ? 'Notes (Optional)' : 'Reason / Details *'}
                  </label>
                  <textarea
                    rows={3}
                    required={activeModal !== 'link_need'}
                    minLength={activeModal === 'link_need' ? 0 : 5}
                    value={reasonText}
                    onChange={(e) => setReasonText(e.target.value)}
                    placeholder="Provide clear context for audit history..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setActiveModal(null)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  Confirm
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
