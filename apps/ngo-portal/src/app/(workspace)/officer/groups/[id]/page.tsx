'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BellRing,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Edit3,
  FileEdit,
  GitBranch,
  Loader2,
  Lock,
  Plus,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type AssessmentGroupDetail,
  type AssessmentGroupListItem,
  type FieldSubmissionListItem,
  type GroupSubmissionRelation,
  type NeedUrgency,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  CATEGORY_LABELS,
  CONFIDENCE_BAND_LABELS,
  CONFIDENCE_BAND_STYLES,
  GROUP_ORIGIN_LABELS,
  GROUP_STATUS_LABELS,
  GROUP_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatOfficerDate,
  formatOfficerDateTime,
  getClusterEligibilityBadge,
} from '@/components/officer/officer-utils';

export default function OfficerAssessmentGroupDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();

  const [group, setGroup] = useState<AssessmentGroupDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [selectedForDraft, setSelectedForDraft] = useState<string[]>([]);
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleInput, setTitleInput] = useState('');
  const [localityInput, setLocalityInput] = useState('');

  const [addModalOpen, setAddModalOpen] = useState(false);
  const [availableSubs, setAvailableSubs] = useState<FieldSubmissionListItem[]>([]);
  const [subToAdd, setSubToAdd] = useState('');
  const [relationToAdd, setRelationToAdd] = useState<GroupSubmissionRelation>('supporting');
  const [expandedSubIds, setExpandedSubIds] = useState<string[]>([]);
  const [splitModalOpen, setSplitModalOpen] = useState(false);
  const [splitTitle, setSplitTitle] = useState('');
  const [otherGroups, setOtherGroups] = useState<AssessmentGroupListItem[]>([]);
  const [movingSubId, setMovingSubId] = useState<string | null>(null);
  const [moveTargetGroupId, setMoveTargetGroupId] = useState('');
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [deleteReason, setDeleteReason] = useState('');

  const loadGroup = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.needsOfficer.getGroup(id);
      setGroup(data);
      setTitleInput(data.title);
      setLocalityInput(data.locality || '');
      setSelectedForDraft(
        data.submissions
          .filter(
            (m) =>
              m.relation_type !== 'duplicate' &&
              m.relation_type !== 'kept_separate' &&
              m.submission.status !== 'duplicate_linked'
          )
          .map((m) => m.submission.id)
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Assessment Group.'));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadGroup();
  }, [loadGroup]);

  const handleRename = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!titleInput.trim()) return;
    setBusy(true);
    try {
      const updated = await apiClient.needsOfficer.updateGroup(id, {
        title: titleInput.trim(),
        locality: localityInput.trim() || undefined,
      });
      setGroup(updated);
      setEditingTitle(false);
      setFeedback('Assessment Group updated.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to update Assessment Group.'));
    } finally {
      setBusy(false);
    }
  };

  const openAddModal = async () => {
    setAddModalOpen(true);
    try {
      const res = await apiClient.needsOfficer.listSubmissions({ limit: 50 });
      const existingIds = new Set((group?.submissions || []).map((m) => m.submission.id));
      const filtered = res.items.filter((s) => !existingIds.has(s.id));
      setAvailableSubs(filtered);
      setSubToAdd(filtered[0]?.id || '');
    } catch {
      setAvailableSubs([]);
    }
  };

  const handleAddSubmission = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!subToAdd) return;
    setBusy(true);
    try {
      const updated = await apiClient.needsOfficer.addSubmissionToGroup(id, {
        submission_id: subToAdd,
        relation_type: relationToAdd,
      });
      setGroup(updated);
      setAddModalOpen(false);
      setFeedback('Submission added to group.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not add submission.'));
    } finally {
      setBusy(false);
    }
  };

  const handleRelationChange = async (
    submissionId: string,
    relation_type: GroupSubmissionRelation
  ) => {
    setBusy(true);
    try {
      const updated = await apiClient.needsOfficer.updateGroupSubmissionRelation(
        id,
        submissionId,
        { relation_type }
      );
      setGroup(updated);
      setFeedback(`Updated submission classification to ${relation_type.replace(/_/g, ' ')}.`);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not update submission classification.'));
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveSubmission = async (submissionId: string) => {
    setBusy(true);
    try {
      const updated = await apiClient.needsOfficer.removeSubmissionFromGroup(id, submissionId);
      setGroup(updated);
      setSelectedForDraft((prev) => prev.filter((x) => x !== submissionId));
      setFeedback('Removed submission from group (original record remains intact).');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not remove submission.'));
    } finally {
      setBusy(false);
    }
  };

  const handleSubmissionUrgencyChange = async (submissionId: string, urgency: NeedUrgency) => {
    setBusy(true);
    try {
      await apiClient.needsOfficer.updateSubmissionVerification(submissionId, { urgency });
      await loadGroup();
      setFeedback(`Updated report priority to ${URGENCY_LABELS[urgency]}.`);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not update submission priority.'));
    } finally {
      setBusy(false);
    }
  };

  const handleDuplicateDecision = async (
    submissionId: string,
    action: 'confirm_unique' | 'keep_separate'
  ) => {
    setBusy(true);
    try {
      await apiClient.needsOfficer.reviewSubmissionDuplicates(submissionId, {
        action,
        reason:
          action === 'confirm_unique'
            ? 'Officer reviewed in Assessment Group and confirmed report is unique.'
            : 'Officer reviewed in Assessment Group and kept report separate.',
      });
      await loadGroup();
      setFeedback(
        action === 'confirm_unique'
          ? 'Confirmed report as unique (not a duplicate).'
          : 'Marked report as kept separate (original record preserved).'
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not update duplicate review state.'));
    } finally {
      setBusy(false);
    }
  };

  const handleCreateDraftFromSelected = () => {
    const query = new URLSearchParams();
    query.set('groupId', id);
    if (selectedForDraft.length > 0) {
      query.set('submissionIds', selectedForDraft.join(','));
    }
    router.push(`/officer/drafts/new?${query.toString()}`);
  };

  const handleDeleteGroup = async () => {
    if (!group) return;
    setBusy(true);
    setError(null);
    try {
      await apiClient.needsOfficer.deleteGroup(group.id, deleteReason.trim() || undefined);
      setDeleteModalOpen(false);
      router.push('/officer/groups');
    } catch (err) {
      setDeleteModalOpen(false);
      setError(getSafeUserErrorMessage(err, 'Unable to delete this Assessment Group.'));
    } finally {
      setBusy(false);
    }
  };

  const handleFinalizeGroup = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.finalizeGroup(id, {
        notes: 'Group membership confirmed and finalized by Needs Officer.',
      });
      setGroup(updated);
      setFeedback(
        'Assessment Group finalized and locked against automatic background changes. Ready to generate its Need Draft.'
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to finalize Assessment Group.'));
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateDraftFromFinalized = async () => {
    setBusy(true);
    setError(null);
    try {
      const draft = await apiClient.needsOfficer.generateDraftFromGroup(id);
      router.push(`/officer/drafts/${draft.id}`);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to generate Need Draft for this group.'));
      setBusy(false);
    }
  };

  const handleSplitSelected = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!splitTitle.trim() || selectedForDraft.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const newGroup = await apiClient.needsOfficer.splitGroup(id, {
        submission_ids: selectedForDraft,
        new_group_title: splitTitle.trim(),
        new_group_locality: group?.locality || undefined,
      });
      setSplitModalOpen(false);
      setSplitTitle('');
      router.push(`/officer/groups/${newGroup.id}`);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to split selected reports into a new group.'));
    } finally {
      setBusy(false);
    }
  };

  const openMoveModal = async (submissionId: string) => {
    setMovingSubId(submissionId);
    try {
      const res = await apiClient.needsOfficer.listGroups({ limit: 50 });
      const candidates = res.items.filter((g) => g.id !== id && !g.is_finalized);
      setOtherGroups(candidates);
      setMoveTargetGroupId(candidates[0]?.id || '');
    } catch {
      setOtherGroups([]);
    }
  };

  const handleMoveSubmission = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!movingSubId || !moveTargetGroupId) return;
    setBusy(true);
    setError(null);
    try {
      await apiClient.needsOfficer.moveSubmissionBetweenGroups(id, {
        submission_id: movingSubId,
        target_group_id: moveTargetGroupId,
      });
      setMovingSubId(null);
      await loadGroup();
      setFeedback('Moved submission to the target Assessment Group.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to move submission.'));
    } finally {
      setBusy(false);
    }
  };

  const handleAlertDecision = async (
    matchId: string,
    decision: 'related_but_separate' | 'rejected'
  ) => {
    setBusy(true);
    try {
      await apiClient.needsOfficer.decideSimilarityMatch(matchId, {
        decision,
        notes: 'Reviewed finalized-group alert in Assessment Group workspace.',
      });
      await loadGroup();
      setFeedback('Alert decision saved.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to record alert decision.'));
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyCluster = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.verifyAssessmentGroup(id);
      setGroup(updated);
      setFeedback(
        updated.is_ai_supported_cluster
          ? 'Group context verification completed. Officer confirmation is still required before any consequential action.'
          : `Cluster verification status updated: ${updated.cluster_presentation_label || 'Unverified Candidate Cluster'}.`
      );
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to run group context verification. Manual review workflows remain available.'
        )
      );
    } finally {
      setBusy(false);
    }
  };

  const handleClusterReview = async (decision: 'confirmed' | 'rejected') => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.reviewAssessmentGroup(id, {
        decision,
        notes:
          decision === 'confirmed'
            ? 'Candidate cluster confirmed by Needs Officer after manual context review.'
            : 'Candidate cluster rejected by Needs Officer; original submissions remain intact.',
      });
      setGroup(updated);
      setFeedback(
        decision === 'confirmed'
          ? 'Candidate cluster confirmed by officer. Finalize when ready to prepare a Need Draft.'
          : 'Candidate cluster rejected. Source submissions remain untouched.'
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to record cluster review decision.'));
    } finally {
      setBusy(false);
    }
  };

  const toggleExpandSub = (subId: string) => {
    setExpandedSubIds((prev) =>
      prev.includes(subId) ? prev.filter((x) => x !== subId) : [...prev, subId]
    );
  };

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading assessment group...</span>
      </div>
    );
  }

  if (!group) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-2 text-xs">
        <p className="font-bold text-rose-700">{error || 'Assessment Group not found.'}</p>
        <Link href="/officer/groups" className="text-teal-700 font-semibold underline">
          Back to Assessment Groups
        </Link>
      </div>
    );
  }

  const clusterBadge = getClusterEligibilityBadge(group);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="space-y-1">
          <Link
            href="/officer/groups"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Assessment Groups
          </Link>
          {editingTitle ? (
            <form onSubmit={handleRename} className="flex flex-wrap items-center gap-2 pt-1">
              <input
                type="text"
                value={titleInput}
                onChange={(e) => setTitleInput(e.target.value)}
                className="px-2.5 py-1.5 text-sm font-semibold rounded-lg border border-slate-300"
              />
              <input
                type="text"
                value={localityInput}
                onChange={(e) => setLocalityInput(e.target.value)}
                placeholder="Locality"
                className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300"
              />
              <button
                type="submit"
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold"
              >
                Save
              </button>
              <button
                type="button"
                onClick={() => setEditingTitle(false)}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
              >
                Cancel
              </button>
            </form>
          ) : (
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-slate-900">{group.title}</h1>
              <button
                type="button"
                onClick={() => setEditingTitle(true)}
                aria-label="Rename group"
                className="p-1 rounded text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <Edit3 className="w-4 h-4" />
              </button>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`px-2 py-0.5 rounded-full border font-semibold ${GROUP_STATUS_STYLES[group.status]}`}
            >
              {GROUP_STATUS_LABELS[group.status]}
            </span>
            {group.group_origin && (
              <span className="px-2 py-0.5 rounded-full border bg-slate-50 text-slate-700 border-slate-200 font-medium">
                {GROUP_ORIGIN_LABELS[group.group_origin]}
              </span>
            )}
            {group.is_finalized && (
              <span
                data-testid="group-detail-finalized-badge"
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full border bg-teal-50 text-teal-900 border-teal-300 font-semibold"
              >
                <Lock className="w-3 h-3" /> Finalized &amp; Locked
              </span>
            )}
            <span
              data-testid="group-detail-eligibility-badge"
              className={`px-2 py-0.5 rounded-full border font-semibold ${clusterBadge.style}`}
            >
              {clusterBadge.label}
            </span>
            {group.primary_category && (
              <span className="px-2 py-0.5 rounded-full border font-semibold bg-slate-100 text-slate-700 border-slate-200">
                {CATEGORY_LABELS[group.primary_category] || group.primary_category}
              </span>
            )}
            {group.highest_urgency && (
              <span
                className={`px-2 py-0.5 rounded-full border font-semibold ${URGENCY_STYLES[group.highest_urgency]}`}
              >
                Priority: {URGENCY_LABELS[group.highest_urgency]}
              </span>
            )}
            {(group.confirmed_duplicate_count ?? 0) > 0 && (
              <span className="px-2 py-0.5 rounded-full border bg-purple-50 text-purple-800 border-purple-200 font-semibold">
                {group.confirmed_duplicate_count} confirmed duplicate
                {(group.confirmed_duplicate_count ?? 0) === 1 ? '' : 's'}
              </span>
            )}
            {(group.pending_duplicate_count ?? 0) > 0 && (
              <span className="px-2 py-0.5 rounded-full border bg-amber-50 text-amber-800 border-amber-200 font-semibold">
                {group.pending_duplicate_count} suggested duplicate
                {(group.pending_duplicate_count ?? 0) === 1 ? '' : 's'} (unconfirmed)
              </span>
            )}
            {group.locality && <span className="text-slate-600">{group.locality}</span>}
            <span className="text-slate-400">
              • Original reports preserved (officer verification required)
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!group.is_finalized && (
            <>
              <button
                type="button"
                onClick={openAddModal}
                data-testid="group-add-submission-btn"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
              >
                <Plus className="w-3.5 h-3.5" /> Add Submission
              </button>
              {selectedForDraft.length > 0 && group.submissions.length > 1 && (
                <button
                  type="button"
                  onClick={() => {
                    setSplitTitle(`${group.title} (Split)`);
                    setSplitModalOpen(true);
                  }}
                  data-testid="group-split-btn"
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
                >
                  <GitBranch className="w-3.5 h-3.5" /> Split Selected ({selectedForDraft.length})
                </button>
              )}
              <button
                type="button"
                disabled={busy || group.submissions.length === 0}
                onClick={handleFinalizeGroup}
                data-testid="group-finalize-btn"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold disabled:opacity-50"
              >
                <Lock className="w-3.5 h-3.5" /> Finalize Group
              </button>
            </>
          )}
          {group.linked_need_id ? (
            <Link
              href={`/officer/drafts/${group.linked_need_id}`}
              data-testid="group-resume-draft-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <FileEdit className="w-3.5 h-3.5" />
              Resume Linked Draft
            </Link>
          ) : group.is_finalized ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleGenerateDraftFromFinalized}
              data-testid="group-generate-ai-draft-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              Generate AI-Assisted Need Draft
            </button>
          ) : (
            <button
              type="button"
              onClick={handleCreateDraftFromSelected}
              data-testid="group-create-draft-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <FileEdit className="w-3.5 h-3.5" />
              Create Need Draft ({selectedForDraft.length} selected)
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setDeleteReason('');
              setDeleteModalOpen(true);
            }}
            data-testid="group-detail-delete-btn"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold disabled:opacity-50"
          >
            <Trash2 className="w-3.5 h-3.5" /> Delete Group
          </button>
        </div>
      </div>

      {error && (
        <div
          data-testid="group-inline-error"
          className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {deleteModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="delete-group-confirm-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden text-xs">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Delete Assessment Group</h2>
              <button
                type="button"
                onClick={() => setDeleteModalOpen(false)}
                aria-label="Close delete dialog"
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3">
              <p className="text-slate-700">
                Delete <strong className="text-slate-900">{group.title}</strong>?
              </p>
              <p className="text-slate-600 bg-slate-50 border border-slate-200 rounded-lg p-3">
                Deleting this group removes its membership associations only. All underlying field
                submissions, attachments, and community needs remain intact and can be investigated
                or grouped again.
              </p>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Reason (Optional — recorded in audit log)
                </label>
                <input
                  type="text"
                  maxLength={500}
                  value={deleteReason}
                  onChange={(e) => setDeleteReason(e.target.value)}
                  placeholder="e.g. Reports belong to separate incidents"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => setDeleteModalOpen(false)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleDeleteGroup}
                  data-testid="confirm-delete-group-btn"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold disabled:opacity-50"
                >
                  {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  <span>Delete Group</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      {/* Phase 4 Group Context Verification & Human Review Panel */}
      <div
        data-testid="group-context-verification-panel"
        className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3"
      >
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2.5">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xs font-bold text-slate-900">
                Group Context Verification &amp; Officer Review
              </h2>
              <span
                data-testid="group-panel-eligibility-badge"
                className={`px-2 py-0.5 rounded-full border text-[11px] font-semibold ${clusterBadge.style}`}
              >
                {clusterBadge.label}
              </span>
              {group.ai_verification_stale && (
                <span
                  data-testid="group-stale-badge"
                  className="px-2 py-0.5 rounded-full border bg-amber-100 border-amber-300 text-amber-950 text-[11px] font-semibold"
                >
                  Stale — Source or Membership Changed
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-500">
              AI context assessment evaluates group compatibility only and never merges records,
              commits resources, or guarantees aid delivery. Officer confirmation is required.
            </p>
          </div>
          {!group.is_finalized && group.human_review_decision !== 'rejected' && (
            <div className="flex flex-wrap items-center gap-1.5 shrink-0">
              <button
                type="button"
                disabled={busy}
                onClick={handleVerifyCluster}
                data-testid="group-verify-context-btn"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold disabled:opacity-50"
              >
                <Sparkles className="w-3 h-3 text-teal-600" />
                <span>{group.ai_verified_at ? 'Re-Verify Context' : 'Verify Context'}</span>
              </button>
              {group.human_review_decision !== 'confirmed' && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleClusterReview('confirmed')}
                  data-testid="group-confirm-cluster-btn"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-900 text-[11px] font-semibold disabled:opacity-50"
                >
                  <CheckCircle2 className="w-3 h-3" />
                  <span>Confirm Cluster</span>
                </button>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={() => handleClusterReview('rejected')}
                data-testid="group-reject-cluster-btn"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-[11px] font-semibold disabled:opacity-50"
              >
                <X className="w-3 h-3" />
                <span>Reject Cluster</span>
              </button>
            </div>
          )}
        </div>

        {group.ai_verification_stale && (
          <div
            data-testid="group-stale-warning"
            className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900"
          >
            Previous context verification is stale because cluster membership, source need records,
            or the verification window expired. This group is currently treated as an unverified
            candidate until re-verified or manually confirmed by an officer.
          </div>
        )}

        {group.ai_verification_explanation && !group.ai_verification_stale && (
          <div className="space-y-2 text-xs">
            <p className="text-slate-700 bg-slate-50 border border-slate-200/80 rounded-lg p-2.5">
              {group.ai_verification_explanation}
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-[11px]">
              {(group.ai_supporting_factors?.length ?? 0) > 0 && (
                <div className="p-2.5 rounded-lg bg-emerald-50/50 border border-emerald-200/80">
                  <p className="font-semibold text-emerald-900 mb-1">Supporting Context</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-emerald-800">
                    {group.ai_supporting_factors?.map((item, idx) => (
                      <li key={`sup-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {(group.ai_conflicting_signals?.length ?? 0) > 0 && (
                <div className="p-2.5 rounded-lg bg-rose-50/50 border border-rose-200/80">
                  <p className="font-semibold text-rose-900 mb-1">Conflicting Signals</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-rose-800">
                    {group.ai_conflicting_signals?.map((item, idx) => (
                      <li key={`conf-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {(group.ai_limitations?.length ?? 0) > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-50/50 border border-amber-200/80">
                  <p className="font-semibold text-amber-900 mb-1">Limitations</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-amber-800">
                    {group.ai_limitations?.map((item, idx) => (
                      <li key={`lim-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
              {(group.ai_missing_context?.length ?? 0) > 0 && (
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  <p className="font-semibold text-slate-800 mb-1">Missing Information</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
                    {group.ai_missing_context?.map((item, idx) => (
                      <li key={`miss-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500 pt-1 border-t border-slate-100">
          {group.ai_verified_at ? (
            <span>Last evaluated: {formatOfficerDateTime(group.ai_verified_at)}</span>
          ) : (
            <span>No AI context verification recorded yet — deterministic candidate only.</span>
          )}
          {group.ai_recommended_action && !group.ai_verification_stale && (
            <span>
              Advisory action:{' '}
              <strong className="text-slate-700">
                {group.ai_recommended_action.replace(/_/g, ' ')}
              </strong>
            </span>
          )}
          {group.human_review_decision && (
            <span>
              Officer decision:{' '}
              <strong className="text-slate-800">
                {group.human_review_decision === 'confirmed' ? 'Confirmed' : 'Rejected'}
              </strong>
              {group.human_reviewed_at
                ? ` (${formatOfficerDateTime(group.human_reviewed_at)})`
                : ''}
            </span>
          )}
        </div>
      </div>

      {/* Review Alerts for New Reports Matching a Finalized Group */}
      {(group.finalized_group_alerts?.length ?? 0) > 0 && (
        <div
          data-testid="finalized-group-alerts-panel"
          className="bg-rose-50 border border-rose-200 rounded-xl p-4 space-y-2.5"
        >
          <div className="flex items-start gap-2 text-rose-900">
            <BellRing className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-xs font-bold">
                New Related Report Alert — Finalized Group Protected
              </h2>
              <p className="text-[11px] text-rose-800 mt-0.5">
                The background similarity engine detected new report(s) similar to this finalized
                group. Your finalized membership and Need Draft were NOT modified automatically.
              </p>
            </div>
          </div>
          <div className="space-y-2">
            {group.finalized_group_alerts?.map((alert) => (
              <div
                key={alert.id}
                className="bg-white rounded-lg border border-rose-200 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/officer/submissions/${alert.other_submission_id}`}
                      className="font-bold text-slate-900 hover:text-teal-700"
                    >
                      {alert.other_submission_title}
                    </Link>
                    <span
                      className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${CONFIDENCE_BAND_STYLES[alert.confidence_band]}`}
                    >
                      {CONFIDENCE_BAND_LABELS[alert.confidence_band]}
                    </span>
                  </div>
                  {alert.explanations.length > 0 && (
                    <p className="text-[11px] text-slate-600">
                      {alert.explanations.join(' • ')}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleAlertDecision(alert.id, 'related_but_separate')}
                    className="px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold"
                  >
                    Keep Separate
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleAlertDecision(alert.id, 'rejected')}
                    className="px-2.5 py-1 rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-[11px] font-semibold"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Explicit Conflicting Figures Comparison Panel (NEVER auto-summed!) */}
      {group.conflicts.length > 0 && (
        <div
          data-testid="group-conflicts-panel"
          className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-3"
        >
          <div className="flex items-start gap-2 text-amber-900">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-xs font-bold">
                Conflicting Values Across Source Submissions — Officer Verification Required
              </h2>
              <p className="text-[11px] text-amber-800 mt-0.5">
                Values below are shown individually and are never auto-summed or silently merged.
                Determine whether reports overlap, represent distinct groups, or require
                clarification.
              </p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {group.conflicts.map((conflict) => (
              <div
                key={conflict.field_name}
                className="bg-white rounded-lg border border-amber-200 p-3 text-xs space-y-1.5"
              >
                <p className="font-bold text-slate-800">{conflict.label}</p>
                <ul className="space-y-1">
                  {conflict.values.map((v) => (
                    <li
                      key={`${conflict.field_name}-${v.submission_id}`}
                      className="flex items-center justify-between gap-2 text-[11px]"
                    >
                      <Link
                        href={`/officer/submissions/${v.submission_id}`}
                        className="text-slate-700 hover:text-teal-700 truncate"
                      >
                        {v.submission_title}
                      </Link>
                      <span className="font-bold text-amber-900 shrink-0">{v.value}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Submissions Comparison Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900">
            Grouped Submissions ({group.submissions.length})
          </h2>
          <span className="text-[11px] text-slate-500">
            Select submissions to include as source evidence in a Need Draft
          </span>
        </div>
        {group.submissions.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            No submissions in this group yet. Use &ldquo;Add Submission&rdquo; to relate ground
            reports.
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {group.submissions.map((member) => {
              const sub = member.submission;
              const isChecked = selectedForDraft.includes(sub.id);
              const clusterBadge = getClusterEligibilityBadge(group);

  return (
                <div
                  key={member.link_id}
                  className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <input
                      type="checkbox"
                      aria-label={`Select ${sub.title} for Need Draft`}
                      checked={isChecked}
                      onChange={() =>
                        setSelectedForDraft((prev) =>
                          prev.includes(sub.id)
                            ? prev.filter((x) => x !== sub.id)
                            : [...prev, sub.id]
                        )
                      }
                      className="mt-1 rounded border-slate-300 text-teal-600"
                    />
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          href={`/officer/submissions/${sub.id}`}
                          className="font-bold text-slate-900 hover:text-teal-700"
                        >
                          {sub.title}
                        </Link>
                        <span
                          className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[sub.urgency]}`}
                        >
                          {URGENCY_LABELS[sub.urgency]}
                        </span>
                        {sub.duplicate_review_state === 'pending_review' && (
                          <span className="px-2 py-0.5 rounded-full border bg-amber-50 text-amber-800 border-amber-200 text-[10px] font-semibold">
                            Suggested duplicate (unconfirmed)
                          </span>
                        )}
                        {sub.duplicate_review_state === 'merged' && (
                          <span className="px-2 py-0.5 rounded-full border bg-purple-50 text-purple-800 border-purple-200 text-[10px] font-semibold">
                            Confirmed Duplicate
                          </span>
                        )}
                        {sub.duplicate_review_state === 'kept_separate' && (
                          <span className="px-2 py-0.5 rounded-full border bg-slate-100 text-slate-700 border-slate-300 text-[10px] font-semibold">
                            Kept Separate
                          </span>
                        )}
                      </div>
                      <p className="text-slate-600">{sub.short_description}</p>
                      <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                        <span>By {sub.submitter_name}</span>
                        <span>{formatOfficerDate(sub.submitted_at)}</span>
                        {sub.pin_code && <span>PIN: {sub.pin_code}</span>}
                        {sub.landmark && <span>Near: {sub.landmark}</span>}
                        <span className="font-semibold text-slate-700">
                          Families: {sub.affected_families_count ?? 'Not reported'}
                        </span>
                        <span className="font-semibold text-slate-700">
                          People: {sub.affected_people_count ?? 'Not reported'}
                        </span>
                        <button
                          type="button"
                          onClick={() => toggleExpandSub(sub.id)}
                          className="inline-flex items-center gap-1 text-teal-700 font-semibold hover:underline"
                        >
                          {expandedSubIds.includes(sub.id) ? (
                            <>
                              Hide Details <ChevronUp className="w-3 h-3" />
                            </>
                          ) : (
                            <>
                              Expand Report <ChevronDown className="w-3 h-3" />
                            </>
                          )}
                        </button>
                      </div>
                      {expandedSubIds.includes(sub.id) && (
                        <div className="mt-2 p-3 rounded-lg bg-slate-50 border border-slate-200 text-[11px] text-slate-700 space-y-1">
                          <p>
                            <span className="font-semibold">Location: </span>
                            {[sub.locality, sub.ward_or_gp, sub.city, sub.state_province]
                              .filter(Boolean)
                              .join(', ')}
                            {sub.pin_code ? ` (PIN ${sub.pin_code})` : ''}
                          </p>
                          {sub.landmark && (
                            <p>
                              <span className="font-semibold">Landmark: </span>
                              {sub.landmark}
                            </p>
                          )}
                          {sub.beneficiary_family_info && (
                            <p>
                              <span className="font-semibold">Beneficiary Context: </span>
                              {sub.beneficiary_family_info}
                            </p>
                          )}
                          <p>
                            <Link
                              href={`/officer/submissions/${sub.id}`}
                              className="text-teal-700 font-semibold underline"
                            >
                              Open full source submission record &amp; attachments →
                            </Link>
                          </p>
                        </div>
                      )}
                      {sub.duplicate_review_state === 'pending_review' && (
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleDuplicateDecision(sub.id, 'confirm_unique')}
                            className="px-2 py-1 rounded border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 text-[11px] font-semibold"
                          >
                            Confirm Unique
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleDuplicateDecision(sub.id, 'keep_separate')}
                            className="px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold"
                          >
                            Keep Separate
                          </button>
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <select
                      aria-label={`Priority for ${sub.title}`}
                      value={sub.urgency}
                      disabled={busy}
                      onChange={(e) =>
                        handleSubmissionUrgencyChange(sub.id, e.target.value as NeedUrgency)
                      }
                      className="px-2 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
                    >
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="critical">Critical</option>
                    </select>
                    <select
                      aria-label={`Classification for ${sub.title}`}
                      value={member.relation_type}
                      disabled={busy}
                      onChange={(e) =>
                        handleRelationChange(sub.id, e.target.value as GroupSubmissionRelation)
                      }
                      className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
                    >
                      <option value="primary">Primary Evidence</option>
                      <option value="supporting">Supporting</option>
                      <option value="follow_up">Follow-Up</option>
                      <option value="kept_separate">Keep Separate</option>
                      <option value="duplicate">Duplicate</option>
                    </select>
                    {!group.is_finalized && (
                      <>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => openMoveModal(sub.id)}
                          className="px-2 py-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 text-[11px] font-semibold"
                        >
                          Move
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleRemoveSubmission(sub.id)}
                          aria-label={`Remove ${sub.title} from group`}
                          className="p-1.5 rounded-lg border border-slate-200 text-slate-500 hover:text-rose-700 hover:border-rose-200 hover:bg-rose-50"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {splitModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">
                Split {selectedForDraft.length} Report(s) into New Group
              </h2>
              <button
                type="button"
                onClick={() => setSplitModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleSplitSelected} className="p-5 space-y-3.5 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  New Assessment Group Title *
                </label>
                <input
                  type="text"
                  required
                  value={splitTitle}
                  onChange={(e) => setSplitTitle(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setSplitModalOpen(false)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy || !splitTitle.trim()}
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  Create Split Group
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {movingSubId && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Move Submission to Group</h2>
              <button
                type="button"
                onClick={() => setMovingSubId(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleMoveSubmission} className="p-5 space-y-3.5 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Target Assessment Group *
                </label>
                <select
                  required
                  value={moveTargetGroupId}
                  onChange={(e) => setMoveTargetGroupId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                >
                  {otherGroups.length === 0 && (
                    <option value="">No other open groups available</option>
                  )}
                  {otherGroups.map((og) => (
                    <option key={og.id} value={og.id}>
                      {og.title} ({og.locality || 'No locality'})
                    </option>
                  ))}
                </select>
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setMovingSubId(null)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy || !moveTargetGroupId}
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  Move Submission
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {addModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Add Submission to Group</h2>
              <button
                type="button"
                onClick={() => setAddModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleAddSubmission} className="p-5 space-y-3.5 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Field Submission *
                </label>
                <select
                  required
                  value={subToAdd}
                  onChange={(e) => setSubToAdd(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                >
                  {availableSubs.length === 0 && (
                    <option value="">No remaining submissions available</option>
                  )}
                  {availableSubs.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.title} ({s.city})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Relationship</label>
                <select
                  value={relationToAdd}
                  onChange={(e) => setRelationToAdd(e.target.value as GroupSubmissionRelation)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                >
                  <option value="supporting">Supporting</option>
                  <option value="primary">Primary Evidence</option>
                  <option value="follow_up">Follow-Up</option>
                  <option value="duplicate">Duplicate</option>
                  <option value="kept_separate">Keep Separate</option>
                </select>
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setAddModalOpen(false)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy || !subToAdd}
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  Add Submission
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
