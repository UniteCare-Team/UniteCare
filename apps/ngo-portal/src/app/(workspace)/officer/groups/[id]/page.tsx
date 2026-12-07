'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Edit3,
  FileEdit,
  Loader2,
  Plus,
  Trash2,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type AssessmentGroupDetail,
  type FieldSubmissionListItem,
  type GroupSubmissionRelation,
  type NeedUrgency,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  CATEGORY_LABELS,
  GROUP_STATUS_LABELS,
  GROUP_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatOfficerDate,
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

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading assessment group...</span>
      </div>
    );
  }

  if (error || !group) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-2 text-xs">
        <p className="font-bold text-rose-700">{error || 'Assessment Group not found.'}</p>
        <Link href="/officer/groups" className="text-teal-700 font-semibold underline">
          Back to Assessment Groups
        </Link>
      </div>
    );
  }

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
          <button
            type="button"
            onClick={openAddModal}
            data-testid="group-add-submission-btn"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800"
          >
            <Plus className="w-3.5 h-3.5" /> Add Submission
          </button>
          {group.linked_need_id && (
            <Link
              href={`/officer/drafts/${group.linked_need_id}`}
              data-testid="group-resume-draft-btn"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-teal-300 bg-teal-50 hover:bg-teal-100 text-teal-800 text-xs font-semibold"
            >
              <FileEdit className="w-3.5 h-3.5" />
              Resume Linked Draft
            </Link>
          )}
          <button
            type="button"
            onClick={handleCreateDraftFromSelected}
            data-testid="group-create-draft-btn"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            <FileEdit className="w-3.5 h-3.5" />
            Create Need Draft ({selectedForDraft.length} selected)
          </button>
        </div>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{feedback}</span>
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
                        <span className="font-semibold text-slate-700">
                          Families: {sub.affected_families_count ?? 'Not reported'}
                        </span>
                        <span className="font-semibold text-slate-700">
                          People: {sub.affected_people_count ?? 'Not reported'}
                        </span>
                      </div>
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
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleRemoveSubmission(sub.id)}
                      aria-label={`Remove ${sub.title} from group`}
                      className="p-1.5 rounded-lg border border-slate-200 text-slate-500 hover:text-rose-700 hover:border-rose-200 hover:bg-rose-50"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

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
