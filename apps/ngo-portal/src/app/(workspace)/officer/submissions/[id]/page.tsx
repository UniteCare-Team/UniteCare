'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  ArrowLeft,
  Camera,
  CheckCircle2,
  Copy,
  Download,
  Eye,
  FileEdit,
  FileText,
  Layers,
  Link2,
  Loader2,
  Lock,
  MapPin,
  MessageSquareWarning,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovedNeedListItem,
  type AssessmentGroupListItem,
  type FieldSubmissionDetail,
  type FieldSubmissionListItem,
  type SubmissionAttachmentMetadata,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  SUBMISSION_STATUS_LABELS,
  SUBMISSION_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatActionLabel,
  formatFileSize,
  formatOfficerDateTime,
  formatRoleLabel,
} from '@/components/officer/officer-utils';

export default function OfficerSubmissionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const { refreshCounts } = useOfficerWorkspace();

  const [submission, setSubmission] = useState<FieldSubmissionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [reviewNotes, setReviewNotes] = useState('');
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

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.needsOfficer.getSubmission(id);
      setSubmission(data);
      setReviewNotes(data.review_notes || '');
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load this field submission or you do not have access to it.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleStartReview = async () => {
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const updated = await apiClient.needsOfficer.startSubmissionReview(id, {
        review_notes: reviewNotes.trim() || undefined,
      });
      setSubmission(updated);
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
      const updated = await apiClient.needsOfficer.updateSubmissionNotes(id, {
        review_notes: reviewNotes,
      });
      setSubmission(updated);
      setActionMsg('Review notes saved.');
    } catch (err) {
      setActionErr(getSafeUserErrorMessage(err, 'Could not save review notes.'));
    } finally {
      setBusy(false);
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
        const others = res.items.filter((s) => s.id !== id);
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
      // Non-fatal; user still sees empty dropdown feedback
    }
  };

  const handleModalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      if (activeModal === 'clarification') {
        const updated = await apiClient.needsOfficer.requestClarification(id, {
          reason: reasonText.trim(),
        });
        setSubmission(updated);
        setActionMsg('Clarification requested from submitter.');
      } else if (activeModal === 'duplicate') {
        const updated = await apiClient.needsOfficer.markDuplicate(id, {
          original_submission_id: selectedOriginalId,
          reason: reasonText.trim(),
        });
        setSubmission(updated);
        setActionMsg('Submission marked as duplicate and linked to original record.');
      } else if (activeModal === 'reject') {
        const updated = await apiClient.needsOfficer.rejectSubmission(id, {
          reason: reasonText.trim(),
        });
        setSubmission(updated);
        setActionMsg('Submission rejected.');
      } else if (activeModal === 'group') {
        if (newGroupTitle.trim()) {
          await apiClient.needsOfficer.createGroup({
            title: newGroupTitle.trim(),
            locality: submission?.locality || submission?.city || undefined,
            branch_id: submission?.branch_id || undefined,
            submission_ids: [id],
          });
          setActionMsg('Created new Assessment Group with this submission.');
        } else if (selectedGroupId) {
          await apiClient.needsOfficer.addSubmissionToGroup(selectedGroupId, {
            submission_id: id,
            relation_type: 'supporting',
          });
          setActionMsg('Added submission to Assessment Group.');
        }
        await loadDetail();
      } else if (activeModal === 'link_need') {
        const updated = await apiClient.needsOfficer.linkSubmissionToNeed(id, {
          need_id: selectedNeedId,
          is_follow_up: linkIsFollowUp,
          notes: reasonText.trim() || undefined,
        });
        setSubmission(updated);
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

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading submission details...</span>
      </div>
    );
  }

  if (error || !submission) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-3">
        <div className="flex items-center gap-2 text-rose-700 font-bold text-sm">
          <AlertCircle className="w-4 h-4" />
          <span>Unable to view Field Submission</span>
        </div>
        <p className="text-xs text-slate-600">{error}</p>
        <Link
          href="/officer/submissions"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Field Submissions
        </Link>
      </div>
    );
  }

  const formDocs = submission.attachments.filter(
    (a) => a.attachment_kind === 'form_document' || a.attachment_kind === 'supporting_document'
  );
  const photos = submission.attachments.filter((a) => a.attachment_kind === 'photograph');
  const geoPhotos = submission.attachments.filter(
    (a) => a.attachment_kind === 'geo_tagged_photograph'
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link
            href="/officer/submissions"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Field Submissions
          </Link>
          <h1 className="text-xl font-bold text-slate-900">{submission.title}</h1>
          <div className="flex flex-wrap items-center gap-2 text-xs">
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
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
              <Lock className="w-3 h-3" /> Private NGO Evidence
            </span>
          </div>
        </div>
      </div>

      {/* Action Feedback */}
      {actionMsg && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{actionMsg}</span>
        </div>
      )}
      {actionErr && (
        <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{actionErr}</span>
        </div>
      )}

      {/* Officer Action Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-xs flex flex-wrap items-center gap-2">
        {submission.status !== 'under_review' &&
          submission.status !== 'processed' &&
          submission.status !== 'rejected' && (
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
        <button
          type="button"
          disabled={busy}
          onClick={() => openModal('group')}
          data-testid="action-add-to-group"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold"
        >
          <Layers className="w-3.5 h-3.5 text-teal-600" />
          Add to Assessment Group
        </button>
        <button
          type="button"
          onClick={() => router.push(`/officer/drafts/new?submissionId=${submission.id}`)}
          data-testid="action-create-need-draft"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
        >
          <FileEdit className="w-3.5 h-3.5" />
          Create Need Draft
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => openModal('link_need')}
          data-testid="action-link-need"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold"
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
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-semibold"
            >
              <MessageSquareWarning className="w-3.5 h-3.5" />
              Request Clarification
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => openModal('duplicate')}
              data-testid="action-mark-duplicate"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
            >
              <Copy className="w-3.5 h-3.5" />
              Mark Duplicate
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => openModal('reject')}
              data-testid="action-reject-submission"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
            >
              <XCircle className="w-3.5 h-3.5" />
              Reject
            </button>
          </>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Main Evidence Details */}
        <div className="lg:col-span-2 space-y-5">
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
            <h2 className="text-sm font-bold text-slate-900">Original Field Report</h2>
            <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed">
              {submission.description}
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-100 text-xs">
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
                <span className="text-slate-400 block">Source of Information</span>
                <span className="font-semibold text-slate-800">
                  {submission.source_of_information || 'Not specified'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">Location &amp; Address (Private)</span>
                <span className="font-semibold text-slate-800">
                  {[
                    submission.address_line,
                    submission.locality,
                    submission.city,
                    submission.district,
                    submission.state_province,
                  ]
                    .filter(Boolean)
                    .join(', ')}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">Affected People / Families</span>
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
              <div className="pt-3 border-t border-slate-100 text-xs">
                <span className="text-slate-400 block mb-1">Additional Notes</span>
                <p className="text-slate-700 whitespace-pre-wrap">{submission.additional_notes}</p>
              </div>
            )}

            {submission.clarification_request_notes && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs space-y-1">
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
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1">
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
              <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-xs flex items-center justify-between gap-2">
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
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs">
                <p className="font-semibold text-rose-900">Rejection Reason</p>
                <p className="text-rose-800 mt-0.5">{submission.rejection_reason}</p>
              </div>
            )}

            {/* AI Extraction Result — displayed ONLY if a real backend extraction exists */}
            {submission.ai_extraction_result && (
              <div className="p-3 rounded-lg bg-indigo-50 border border-indigo-200 text-xs space-y-1">
                <p className="font-semibold text-indigo-900">AI-Extracted Data</p>
                <pre className="text-[11px] text-indigo-950 overflow-x-auto">
                  {JSON.stringify(submission.ai_extraction_result, null, 2)}
                </pre>
              </div>
            )}
          </section>

          {/* Private Attachments Section */}
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">
                Private Attachments ({submission.attachments.length})
              </h2>
              <span className="text-[11px] text-slate-500 flex items-center gap-1">
                <Lock className="w-3 h-3" /> Loaded on demand with NGO authorization
              </span>
            </div>

            {submission.attachments.length === 0 ? (
              <p className="text-xs text-slate-500">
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
                        <h3 className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                          <section.icon className="w-3.5 h-3.5 text-teal-600" />
                          <span>{section.title}</span>
                        </h3>
                        <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
                          {section.list.map((att) => (
                            <div
                              key={att.id}
                              className="p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs"
                            >
                              <div className="min-w-0">
                                <p className="font-semibold text-slate-800 truncate">
                                  {att.file_name}
                                </p>
                                <p className="text-[11px] text-slate-500">
                                  {att.mime_type} • {formatFileSize(att.file_size_bytes)}
                                  {att.caption ? ` • ${att.caption}` : ''}
                                </p>
                                {att.attachment_kind === 'geo_tagged_photograph' &&
                                  (att.geo_latitude != null || att.geo_location_label) && (
                                    <p className="text-[11px] text-teal-700 mt-0.5">
                                      Geo metadata:{' '}
                                      {att.geo_location_label ||
                                        `${att.geo_latitude?.toFixed(5)}, ${att.geo_longitude?.toFixed(5)}`}
                                      {att.geo_captured_at
                                        ? ` (${formatOfficerDateTime(att.geo_captured_at)})`
                                        : ''}
                                    </p>
                                  )}
                              </div>
                              <div className="flex items-center gap-2 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => setPreviewAttachment(att)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-semibold text-slate-700"
                                >
                                  <Eye className="w-3 h-3" /> Preview
                                </button>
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
                          ))}
                        </div>
                      </div>
                    )
                )}
              </div>
            )}
          </section>
        </div>

        {/* Sidebar: Review Notes & Status History */}
        <div className="space-y-5">
          <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Officer Review Notes</h2>
            <textarea
              rows={4}
              value={reviewNotes}
              onChange={(e) => setReviewNotes(e.target.value)}
              placeholder="Add verification observations or internal notes..."
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
            />
            <button
              type="button"
              disabled={busy}
              onClick={handleSaveNotes}
              className="w-full py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold disabled:opacity-50"
            >
              Save Notes
            </button>
          </section>

          <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Status &amp; Audit History</h2>
            {submission.audit_history.length === 0 ? (
              <p className="text-xs text-slate-500">No history recorded yet.</p>
            ) : (
              <ul className="space-y-2.5 text-xs">
                {submission.audit_history.map((ev) => (
                  <li key={ev.id} className="border-l-2 border-teal-500 pl-3 py-0.5 space-y-0.5">
                    <p className="font-semibold text-slate-800">{formatActionLabel(ev.action)}</p>
                    {ev.reason && <p className="text-[11px] text-slate-600">{ev.reason}</p>}
                    <p className="text-[10px] text-slate-400">
                      {ev.actor_name} • {formatOfficerDateTime(ev.created_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>

      {/* On-Demand Private Attachment Preview Modal */}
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
              {previewAttachment.mime_type.startsWith('image/') ? (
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
              ) : (
                <iframe
                  title={previewAttachment.file_name}
                  src={apiClient.needsOfficer.getAttachmentDownloadUrl(
                    submission.id,
                    previewAttachment.id,
                    true
                  )}
                  className="w-full h-[65vh] border border-slate-200 rounded bg-white"
                />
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
                      placeholder="e.g. Ward 14 Flood Assessment"
                      className="w-full px-3 py-2 rounded-lg border border-slate-300"
                    />
                  </div>
                </>
              )}

              {activeModal === 'link_need' && (
                <>
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">
                      Target NGO Community Need *
                    </label>
                    <select
                      required
                      value={selectedNeedId}
                      onChange={(e) => setSelectedNeedId(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                    >
                      {existingNeeds.length === 0 && (
                        <option value="">No existing NGO Needs found</option>
                      )}
                      {existingNeeds.map((n) => (
                        <option key={n.id} value={n.id}>
                          {n.title}
                        </option>
                      ))}
                    </select>
                  </div>
                  <label className="flex items-center gap-2 text-slate-700">
                    <input
                      type="checkbox"
                      checked={linkIsFollowUp}
                      onChange={(e) => setLinkIsFollowUp(e.target.checked)}
                      className="rounded border-slate-300 text-teal-600"
                    />
                    <span>Mark as follow-up report (preserves original submission)</span>
                  </label>
                </>
              )}

              {(activeModal === 'clarification' ||
                activeModal === 'duplicate' ||
                activeModal === 'reject' ||
                activeModal === 'link_need') && (
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    {activeModal === 'link_need' ? 'Notes (Optional)' : 'Reason *'}
                  </label>
                  <textarea
                    required={activeModal !== 'link_need'}
                    minLength={activeModal === 'link_need' ? undefined : 5}
                    rows={3}
                    value={reasonText}
                    onChange={(e) => setReasonText(e.target.value)}
                    placeholder="Provide clear audit reason..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              )}

              <div className="pt-2 flex justify-end gap-2">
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
                  data-testid="confirm-submission-modal-btn"
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  {busy ? 'Processing...' : 'Confirm'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
