'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FileEdit,
  Inbox,
  Layers,
  Loader2,
  MapPin,
  Plus,
  Search,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type AssessmentGroupListItem,
  type AssessmentGroupStatus,
  type FieldSubmissionListItem,
  type NeedCategory,
  type NeedUrgency,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  CATEGORY_LABELS,
  GROUP_ORIGIN_LABELS,
  GROUP_STATUS_LABELS,
  GROUP_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_RANK,
  URGENCY_STYLES,
  WORKFLOW_STATUS_LABELS,
  buildGroupDomainTabs,
  formatOfficerDateTime,
  getClusterEligibilityBadge,
} from '@/components/officer/officer-utils';

export default function OfficerAssessmentGroupsPage() {
  const { selectedBranchId, refreshCounts } = useOfficerWorkspace();
  const [groups, setGroups] = useState<AssessmentGroupListItem[]>([]);
  const [catalogCategories, setCatalogCategories] = useState<
    { category: NeedCategory; label: string }[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<AssessmentGroupListItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [selectedCategory, setSelectedCategory] = useState<string>('');
  const [urgencyFilter, setUrgencyFilter] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [sortBy, setSortBy] = useState<'priority' | 'updated_at' | 'report_count'>('priority');
  const [showMoreFilters, setShowMoreFilters] = useState(false);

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
  const [selectedForMerge, setSelectedForMerge] = useState<string[]>([]);
  const [merging, setMerging] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchInput.trim()), 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let active = true;
    apiClient.needsOfficer
      .getCategoriesSkillsCatalog()
      .then((res) => {
        if (!active) return;
        setCatalogCategories(res.categories.map((c) => ({ category: c.category, label: c.label })));
      })
      .catch(() => {
        // Non-blocking fallback uses CATEGORY_LABELS
      });
    return () => {
      active = false;
    };
  }, []);

  const loadGroups = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listGroups({
        branch_id: selectedBranchId || undefined,
        category: (selectedCategory as NeedCategory) || undefined,
        urgency: (urgencyFilter as NeedUrgency) || undefined,
        status: (statusFilter as AssessmentGroupStatus) || undefined,
        sort_by: sortBy,
        search: debouncedSearch || undefined,
        limit: 50,
      });
      setGroups(res.items);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Assessment Groups.'));
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId, selectedCategory, urgencyFilter, statusFilter, sortBy, debouncedSearch]);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  const domainTabs = useMemo(() => {
    const present: NeedCategory[] = [];
    for (const g of groups) {
      if (g.primary_category) present.push(g.primary_category);
      for (const c of g.categories || []) present.push(c);
    }
    return buildGroupDomainTabs(present, catalogCategories);
  }, [groups, catalogCategories]);

  const sortedGroups = useMemo(() => {
    const copy = [...groups];
    if (sortBy === 'priority') {
      copy.sort((a, b) => {
        const urgDiff =
          (URGENCY_RANK[b.highest_urgency || 'medium'] || 0) -
          (URGENCY_RANK[a.highest_urgency || 'medium'] || 0);
        if (urgDiff !== 0) return urgDiff;
        const scoreDiff = (b.priority_score || 0) - (a.priority_score || 0);
        if (scoreDiff !== 0) return scoreDiff;
        const aTime = new Date(a.latest_submission_at || a.updated_at).getTime();
        const bTime = new Date(b.latest_submission_at || b.updated_at).getTime();
        return bTime - aTime;
      });
    } else if (sortBy === 'report_count') {
      copy.sort((a, b) => b.submission_count - a.submission_count);
    } else {
      copy.sort(
        (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
      );
    }
    return copy;
  }, [groups, sortBy]);

  const handleConfirmDeleteGroup = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await apiClient.needsOfficer.deleteGroup(deleteTarget.id);
      setDeleteTarget(null);
      setSelectedForMerge((prev) => prev.filter((id) => id !== res.deleted_group_id));
      setFeedback(res.message);
      await Promise.all([loadGroups(), refreshCounts()]);
    } catch (err) {
      setDeleteTarget(null);
      setError(getSafeUserErrorMessage(err, 'Unable to delete this Assessment Group.'));
    } finally {
      setDeleting(false);
    }
  };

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

  const handleMergeSelected = async () => {
    if (selectedForMerge.length < 2) return;
    setMerging(true);
    setError(null);
    try {
      const [targetGroupId, ...sourceGroupIds] = selectedForMerge;
      await apiClient.needsOfficer.mergeGroups({
        target_group_id: targetGroupId,
        source_group_ids: sourceGroupIds,
        notes: 'Merged by Needs Officer from Similarity Review workspace.',
      });
      setSelectedForMerge([]);
      await loadGroups();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to merge selected groups.'));
    } finally {
      setMerging(false);
    }
  };

  const hasExtraFilters = Boolean(urgencyFilter || statusFilter || sortBy !== 'priority');

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Assessment Groups</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Primary Need Officer workspace. Review related reports by priority, resolve duplicate
            suggestions, and prepare Need Drafts without altering original submissions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 self-start">
          {selectedForMerge.length >= 2 && (
            <button
              type="button"
              disabled={merging}
              onClick={handleMergeSelected}
              data-testid="merge-groups-btn"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs disabled:opacity-50"
            >
              <span>
                {merging ? 'Merging...' : `Merge ${selectedForMerge.length} Groups`}
              </span>
            </button>
          )}
          <Link
            href="/officer/submissions"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
          >
            <Inbox className="w-3.5 h-3.5 text-slate-500" />
            <span>Field Submissions</span>
          </Link>
          <button
            type="button"
            onClick={openCreateModal}
            data-testid="create-group-btn"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-xs"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Create Group</span>
          </button>
        </div>
      </div>

      {/* Extensible Domain Tabs + Search & Progressive Disclosure Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3">
        <div
          role="tablist"
          aria-label="Assessment group categories"
          className="flex flex-wrap items-center gap-2"
        >
          {domainTabs.map((tab) => {
            const active = selectedCategory === tab.value;
            return (
              <button
                key={tab.value || 'all'}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`group-tab-${tab.value || 'all'}`}
                onClick={() => setSelectedCategory(tab.value)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  active
                    ? 'bg-teal-600 text-white border-teal-600 shadow-xs'
                    : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2.5 pt-2 border-t border-slate-100">
          <div className="relative flex-1 min-w-[220px] max-w-md">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              aria-label="Search assessment groups"
              data-testid="groups-search-input"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search by group title or location..."
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowMoreFilters((v) => !v)}
              data-testid="groups-toggle-filters-btn"
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
                showMoreFilters || hasExtraFilters
                  ? 'bg-teal-50 border-teal-300 text-teal-900'
                  : 'bg-white border-slate-300 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>More Filters</span>
            </button>
            {(hasExtraFilters || selectedCategory || debouncedSearch) && (
              <button
                type="button"
                onClick={() => {
                  setSelectedCategory('');
                  setUrgencyFilter('');
                  setStatusFilter('');
                  setSortBy('priority');
                  setSearchInput('');
                }}
                className="text-[11px] font-semibold text-teal-700 hover:underline px-1"
              >
                Reset
              </button>
            )}
          </div>
        </div>

        {showMoreFilters && (
          <div
            data-testid="groups-advanced-filters"
            className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-2.5 border-t border-slate-100"
          >
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Priority Level
              </label>
              <select
                aria-label="Filter groups by priority"
                data-testid="groups-urgency-filter"
                value={urgencyFilter}
                onChange={(e) => setUrgencyFilter(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
              >
                <option value="">All Priorities</option>
                {(Object.keys(URGENCY_LABELS) as NeedUrgency[]).map((u) => (
                  <option key={u} value={u}>
                    {URGENCY_LABELS[u]}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Officer Review Status
              </label>
              <select
                aria-label="Filter groups by status"
                data-testid="groups-status-filter"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
              >
                <option value="">All Statuses</option>
                {(Object.keys(GROUP_STATUS_LABELS) as AssessmentGroupStatus[]).map((st) => (
                  <option key={st} value={st}>
                    {GROUP_STATUS_LABELS[st]}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                Sort Order
              </label>
              <select
                aria-label="Sort assessment groups"
                data-testid="groups-sort-select"
                value={sortBy}
                onChange={(e) =>
                  setSortBy(e.target.value as 'priority' | 'updated_at' | 'report_count')
                }
                className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
              >
                <option value="priority">Priority (Critical first)</option>
                <option value="updated_at">Most Recently Updated</option>
                <option value="report_count">Most Reports Grouped</option>
              </select>
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {feedback && (
        <div
          data-testid="groups-feedback-banner"
          className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2"
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      {/* Priority-Ordered Group Cards */}
      {loading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-10 flex flex-col items-center justify-center text-slate-500">
          <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
          <span className="text-xs">Loading Assessment Groups...</span>
        </div>
      ) : sortedGroups.length === 0 ? (
        <div
          data-testid="groups-empty-state"
          className="bg-white rounded-xl border border-slate-200 p-10 text-center space-y-2"
        >
          <Layers className="w-7 h-7 text-slate-300 mx-auto" />
          <p className="text-sm font-semibold text-slate-800">No Assessment Groups match</p>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Create a group to review related Field Submissions together, verify details, and prepare
            a formal Need Draft.
          </p>
        </div>
      ) : (
        <div data-testid="assessment-groups-list" className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {sortedGroups.map((g) => {
            const urgency = g.highest_urgency || 'medium';
            const category = g.primary_category || 'other';
            const confirmedDups = g.confirmed_duplicate_count ?? 0;
            const pendingDups = g.pending_duplicate_count ?? 0;
            const newReports = g.new_submissions_count ?? 0;
            const reportLabel =
              g.submission_count === 1 ? '1 report grouped' : `${g.submission_count} reports grouped`;
            const clusterBadge = getClusterEligibilityBadge(g);

            return (
              <article
                key={g.id}
                data-testid={`group-card-${g.id}`}
                className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs hover:border-teal-300 transition-colors flex flex-col justify-between gap-4"
              >
                <div className="space-y-3">
                  {/* Badges row */}
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span
                      data-testid={`group-priority-${g.id}`}
                      className={`px-2 py-0.5 rounded-full border font-semibold ${URGENCY_STYLES[urgency]}`}
                    >
                      {URGENCY_LABELS[urgency]}
                    </span>
                    <span className="px-2 py-0.5 rounded-full border border-slate-200 bg-slate-50 text-slate-700 font-medium">
                      {CATEGORY_LABELS[category] || category.replace(/_/g, ' ')}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full border font-semibold ${GROUP_STATUS_STYLES[g.status]}`}
                    >
                      {GROUP_STATUS_LABELS[g.status]}
                    </span>
                    {g.group_origin === 'system_suggested' && !g.is_finalized && (
                      <span
                        data-testid={`group-origin-badge-${g.id}`}
                        className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 font-semibold"
                      >
                        {GROUP_ORIGIN_LABELS.system_suggested}
                      </span>
                    )}
                    {g.is_finalized && (
                      <span
                        data-testid={`group-finalized-badge-${g.id}`}
                        className="px-2 py-0.5 rounded-full bg-teal-50 border border-teal-300 text-teal-900 font-semibold"
                      >
                        Finalized
                      </span>
                    )}
                    <span
                      data-testid={`group-eligibility-badge-${g.id}`}
                      className={`px-2 py-0.5 rounded-full border font-semibold ${clusterBadge.style}`}
                    >
                      {clusterBadge.label}
                    </span>
                    {(g.finalized_alerts_count ?? 0) > 0 && (
                      <span
                        data-testid={`group-alerts-badge-${g.id}`}
                        className="px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 text-rose-800 font-semibold"
                      >
                        {g.finalized_alerts_count} new related alert
                        {g.finalized_alerts_count === 1 ? '' : 's'}
                      </span>
                    )}
                    {newReports > 0 && (
                      <span
                        data-testid={`group-new-indicator-${g.id}`}
                        className="px-2 py-0.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 font-semibold"
                      >
                        {newReports} new
                      </span>
                    )}
                  </div>

                  {/* Title & Location */}
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <Link
                        href={`/officer/groups/${g.id}`}
                        className="text-base font-bold text-slate-900 hover:text-teal-700 block"
                      >
                        {g.title}
                      </Link>
                      {!g.is_finalized && (
                        <label className="inline-flex items-center gap-1 text-[11px] text-slate-500 shrink-0 cursor-pointer">
                          <input
                            type="checkbox"
                            aria-label={`Select ${g.title} to merge`}
                            checked={selectedForMerge.includes(g.id)}
                            onChange={() =>
                              setSelectedForMerge((prev) =>
                                prev.includes(g.id)
                                  ? prev.filter((x) => x !== g.id)
                                  : [...prev, g.id]
                              )
                            }
                            className="rounded border-slate-300 text-indigo-600"
                          />
                          <span>Merge</span>
                        </label>
                      )}
                    </div>
                    <p className="text-xs text-slate-500 mt-1 flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      <span>
                        {[
                          g.locality,
                          g.primary_pin_code ? `PIN ${g.primary_pin_code}` : null,
                          g.primary_landmark ? `Near ${g.primary_landmark}` : null,
                          g.branch_name,
                        ]
                          .filter(Boolean)
                          .join(' • ') || 'Location pending confirmation'}
                      </span>
                    </p>
                  </div>

                  {/* Similarity Explanation Summary */}
                  {Array.isArray(g.similarity_summary?.explanations) &&
                    (g.similarity_summary?.explanations as string[]).length > 0 && (
                      <p className="text-[11px] text-slate-600 bg-slate-50 border border-slate-200/80 rounded-lg px-2.5 py-1.5">
                        <span className="font-semibold text-slate-700">Why grouped: </span>
                        {(g.similarity_summary?.explanations as string[]).slice(0, 3).join(' • ')}
                      </p>
                    )}

                  {g.ai_verification_explanation && !g.ai_verification_stale && (
                    <p
                      data-testid={`group-ai-explanation-${g.id}`}
                      className="text-[11px] text-slate-700 bg-teal-50/40 border border-teal-200/70 rounded-lg px-2.5 py-1.5"
                    >
                      <span className="font-semibold text-teal-900">
                        Context assessment (human review required):{' '}
                      </span>
                      {g.ai_verification_explanation}
                    </p>
                  )}

                  {/* Report & Duplicate Review State */}
                  <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 pt-1">
                    <span className="font-semibold text-slate-800">{reportLabel}</span>
                    {(g.distinct_volunteer_count ?? 0) > 0 && (
                      <span className="text-[11px] text-slate-600">
                        {g.distinct_volunteer_count} volunteer
                        {g.distinct_volunteer_count === 1 ? '' : 's'}
                      </span>
                    )}
                    {confirmedDups > 0 && (
                      <span
                        data-testid={`group-confirmed-dups-${g.id}`}
                        className="px-2 py-0.5 rounded-md bg-slate-100 border border-slate-200 text-[11px] font-medium text-slate-700"
                      >
                        {confirmedDups} confirmed duplicate{confirmedDups === 1 ? '' : 's'}
                      </span>
                    )}
                    {pendingDups > 0 && (
                      <span
                        data-testid={`group-suggested-dups-${g.id}`}
                        className="px-2 py-0.5 rounded-md bg-amber-50 border border-amber-200 text-[11px] font-medium text-amber-900"
                      >
                        {pendingDups} suggested duplicate{pendingDups === 1 ? '' : 's'} (unconfirmed)
                      </span>
                    )}
                    {g.has_conflicts && (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-800">
                        <AlertTriangle className="w-3.5 h-3.5" />
                        Figures differ
                      </span>
                    )}
                  </div>
                </div>

                {/* Footer: Timestamp & Clear Next Action */}
                <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                    <Clock className="w-3.5 h-3.5 text-slate-400" />
                    Updated {formatOfficerDateTime(g.latest_submission_at || g.updated_at)}
                  </span>

                  <div className="flex items-center gap-2">
                    {g.linked_need_id ? (
                      <Link
                        href={`/officer/drafts/${g.linked_need_id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-[11px] font-semibold"
                      >
                        <FileEdit className="w-3 h-3 text-teal-600" />
                        <span>
                          Draft ({WORKFLOW_STATUS_LABELS[g.linked_need_workflow_status || 'draft']})
                        </span>
                      </Link>
                    ) : (
                      <Link
                        href={`/officer/drafts/new?groupId=${g.id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-teal-200 bg-teal-50/70 hover:bg-teal-100 text-teal-900 text-[11px] font-semibold"
                      >
                        <FileEdit className="w-3 h-3" />
                        <span>Create Draft</span>
                      </Link>
                    )}
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(g)}
                      data-testid={`delete-group-btn-${g.id}`}
                      aria-label={`Delete group ${g.title}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50/70 hover:bg-rose-100 text-rose-800 text-[11px] font-semibold"
                    >
                      <Trash2 className="w-3 h-3" />
                      <span>Delete</span>
                    </button>
                    <Link
                      href={`/officer/groups/${g.id}`}
                      data-testid={`open-group-btn-${g.id}`}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-semibold"
                    >
                      <span>Open Group</span>
                      <ArrowRight className="w-3 h-3" />
                    </Link>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Delete Assessment Group Confirmation Modal */}
      {deleteTarget && (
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
                onClick={() => setDeleteTarget(null)}
                aria-label="Close delete dialog"
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3">
              <p className="text-slate-700">
                Delete <strong className="text-slate-900">{deleteTarget.title}</strong>?
              </p>
              <p className="text-slate-600 bg-slate-50 border border-slate-200 rounded-lg p-3">
                Deleting this group removes its membership associations only. All original field
                submissions, attachments, and community needs remain intact and can be assigned to
                another valid group.
              </p>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => setDeleteTarget(null)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={deleting}
                  onClick={handleConfirmDeleteGroup}
                  data-testid="confirm-delete-group-btn"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold disabled:opacity-50"
                >
                  {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  <span>{deleting ? 'Deleting...' : 'Delete Group'}</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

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
