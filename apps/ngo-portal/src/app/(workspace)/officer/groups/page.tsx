'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  AlertTriangle,
  Layers,
  Loader2,
  Plus,
  Search,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type AssessmentGroupListItem,
  type FieldSubmissionListItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  GROUP_STATUS_LABELS,
  GROUP_STATUS_STYLES,
  WORKFLOW_STATUS_LABELS,
  formatOfficerDate,
} from '@/components/officer/officer-utils';

export default function OfficerAssessmentGroupsPage() {
  const { selectedBranchId } = useOfficerWorkspace();
  const [groups, setGroups] = useState<AssessmentGroupListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchInput, setSearchInput] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');

  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newLocality, setNewLocality] = useState('');
  const [newNotes, setNewNotes] = useState('');
  const [availableSubs, setAvailableSubs] = useState<FieldSubmissionListItem[]>([]);
  const [selectedSubIds, setSelectedSubIds] = useState<string[]>([]);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchInput.trim()), 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const loadGroups = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listGroups({
        branch_id: selectedBranchId || undefined,
        search: debouncedSearch || undefined,
        limit: 50,
      });
      setGroups(res.items);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Assessment Groups.'));
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId, debouncedSearch]);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  const openCreateModal = async () => {
    setCreateError(null);
    setNewTitle('');
    setNewLocality('');
    setNewNotes('');
    setSelectedSubIds([]);
    setCreateOpen(true);
    try {
      const res = await apiClient.needsOfficer.listSubmissions({
        branch_id: selectedBranchId || undefined,
        limit: 50,
      });
      setAvailableSubs(res.items);
    } catch {
      setAvailableSubs([]);
    }
  };

  const toggleSub = (sid: string) => {
    setSelectedSubIds((prev) =>
      prev.includes(sid) ? prev.filter((x) => x !== sid) : [...prev, sid]
    );
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setCreating(true);
    setCreateError(null);
    try {
      await apiClient.needsOfficer.createGroup({
        title: newTitle.trim(),
        locality: newLocality.trim() || undefined,
        branch_id: selectedBranchId || undefined,
        notes: newNotes.trim() || undefined,
        submission_ids: selectedSubIds,
      });
      setCreateOpen(false);
      await loadGroups();
    } catch (err) {
      setCreateError(getSafeUserErrorMessage(err, 'Unable to create Assessment Group.'));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Assessment Groups</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Officer-controlled grouping of related Field Submissions. Source records are preserved
            without automatic merging or quantity summation.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateModal}
          data-testid="create-group-btn"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold self-start"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Create Assessment Group</span>
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-xs flex items-center gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            aria-label="Search assessment groups"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by group title or locality..."
            className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-300"
          />
        </div>
        <span className="text-[11px] text-slate-500 hidden sm:inline">
          Manual officer grouping workflow
        </span>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-10 flex flex-col items-center justify-center text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
            <span className="text-xs">Loading assessment groups...</span>
          </div>
        ) : groups.length === 0 ? (
          <div data-testid="groups-empty-state" className="p-10 text-center space-y-2">
            <Layers className="w-7 h-7 text-slate-300 mx-auto" />
            <p className="text-sm font-semibold text-slate-800">No Assessment Groups yet</p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Create a group to compare multiple Field Submissions describing the same situation
              before preparing a formal Community Need Draft.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                  <th className="py-2.5 px-4">Group / Situation</th>
                  <th className="py-2.5 px-3">Locality</th>
                  <th className="py-2.5 px-3">Submissions</th>
                  <th className="py-2.5 px-3">Date Range</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Conflicts</th>
                  <th className="py-2.5 px-3">Linked Need</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {groups.map((g) => (
                  <tr key={g.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4 font-semibold text-slate-900">
                      <Link
                        href={`/officer/groups/${g.id}`}
                        className="hover:text-teal-700"
                      >
                        {g.title}
                      </Link>
                    </td>
                    <td className="py-3 px-3 text-slate-600">{g.locality || '—'}</td>
                    <td className="py-3 px-3 font-semibold text-slate-800">
                      {g.submission_count}
                    </td>
                    <td className="py-3 px-3 text-slate-600 whitespace-nowrap">
                      {g.earliest_submission_at
                        ? `${formatOfficerDate(g.earliest_submission_at)}${
                            g.latest_submission_at &&
                            g.latest_submission_at !== g.earliest_submission_at
                              ? ` – ${formatOfficerDate(g.latest_submission_at)}`
                              : ''
                          }`
                        : '—'}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-semibold ${GROUP_STATUS_STYLES[g.status]}`}
                      >
                        {GROUP_STATUS_LABELS[g.status]}
                      </span>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      {g.has_conflicts ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-semibold">
                          <AlertTriangle className="w-3 h-3" /> Figures Differ
                        </span>
                      ) : (
                        <span className="text-slate-400">None detected</span>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      {g.linked_need_id ? (
                        <Link
                          href={`/officer/drafts/${g.linked_need_id}`}
                          className="text-teal-700 hover:underline font-medium"
                        >
                          {g.linked_need_title}
                          {g.linked_need_workflow_status
                            ? ` (${WORKFLOW_STATUS_LABELS[g.linked_need_workflow_status]})`
                            : ''}
                        </Link>
                      ) : (
                        <span className="text-slate-400">No draft yet</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Group Modal */}
      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create Assessment Group"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Create Assessment Group</h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="p-5 space-y-3.5 text-xs">
              {createError && (
                <div className="p-2.5 rounded bg-rose-50 border border-rose-200 text-rose-800">
                  {createError}
                </div>
              )}
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Group Title / Situation *
                </label>
                <input
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="e.g. Sundarbans Riverbank Erosion Relief"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Locality</label>
                <input
                  type="text"
                  value={newLocality}
                  onChange={(e) => setNewLocality(e.target.value)}
                  placeholder="e.g. Gosaba Block, South 24 Parganas"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Notes</label>
                <textarea
                  rows={2}
                  value={newNotes}
                  onChange={(e) => setNewNotes(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Include Field Submissions (Optional)
                </label>
                <div className="max-h-40 overflow-y-auto border border-slate-200 rounded-lg divide-y divide-slate-100">
                  {availableSubs.length === 0 ? (
                    <p className="p-3 text-slate-400">No submissions available in scope.</p>
                  ) : (
                    availableSubs.map((s) => (
                      <label
                        key={s.id}
                        className="flex items-start gap-2 p-2.5 hover:bg-slate-50 cursor-pointer"
                      >
                        <input
                          type="checkbox"
                          checked={selectedSubIds.includes(s.id)}
                          onChange={() => toggleSub(s.id)}
                          className="mt-0.5 rounded border-slate-300 text-teal-600"
                        />
                        <div className="min-w-0">
                          <p className="font-medium text-slate-800 truncate">{s.title}</p>
                          <p className="text-[10px] text-slate-500">
                            {s.city} • {s.affected_families_count ?? '—'} families
                          </p>
                        </div>
                      </label>
                    ))
                  )}
                </div>
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  data-testid="confirm-create-group-btn"
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  {creating ? 'Creating...' : 'Create Group'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
