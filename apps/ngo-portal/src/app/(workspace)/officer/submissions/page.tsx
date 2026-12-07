'use client';

import React, { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Layers,
  Loader2,
  Lock,
  Paperclip,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type FieldSubmissionListItem,
  type FieldSubmissionStatus,
  type NeedCategory,
  type NeedUrgency,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  MATCHING_STATUS_LABELS,
  MATCHING_STATUS_STYLES,
  SUBMISSION_STATUS_LABELS,
  SUBMISSION_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatOfficerDate,
} from '@/components/officer/officer-utils';

const PAGE_SIZE = 20;

function OfficerSubmissionsContent() {
  const searchParams = useSearchParams();
  const { context, selectedBranchId, refreshCounts } = useOfficerWorkspace();

  const [items, setItems] = useState<FieldSubmissionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<string>(
    searchParams?.get('status') || ''
  );
  const [urgencyFilter, setUrgencyFilter] = useState<string>('');
  const [categoryFilter, setCategoryFilter] = useState<string>('');
  const [dateFrom, setDateFrom] = useState<string>('');
  const [dateTo, setDateTo] = useState<string>('');
  const [searchInput, setSearchInput] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [showFilters, setShowFilters] = useState<boolean>(
    Boolean(searchParams?.get('status'))
  );

  // Create Submission Modal (allows authorized NGO staff to log ground submissions)
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [newTitle, setNewTitle] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [newBranchId, setNewBranchId] = useState('');
  const [newLocality, setNewLocality] = useState('');
  const [newCity, setNewCity] = useState('');
  const [newDistrict, setNewDistrict] = useState('');
  const [newState, setNewState] = useState('');
  const [newAddress, setNewAddress] = useState('');
  const [newUrgency, setNewUrgency] = useState<NeedUrgency>('medium');
  const [newCategory, setNewCategory] = useState<NeedCategory>('food_and_nutrition');
  const [newFamilies, setNewFamilies] = useState('');
  const [newPeople, setNewPeople] = useState('');
  const [newSourceInfo, setNewSourceInfo] = useState('');

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    setPage(0);
  }, [statusFilter, urgencyFilter, categoryFilter, selectedBranchId, dateFrom, dateTo]);

  const loadSubmissions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listSubmissions({
        status: statusFilter || undefined,
        urgency: urgencyFilter || undefined,
        category: categoryFilter || undefined,
        branch_id: selectedBranchId || undefined,
        date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
        date_to: dateTo ? `${dateTo}T23:59:59Z` : undefined,
        search: debouncedSearch || undefined,
        skip: page * PAGE_SIZE,
        limit: PAGE_SIZE,
      });
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(err, 'Unable to load Field Submissions. Please try again.')
      );
    } finally {
      setLoading(false);
    }
  }, [statusFilter, urgencyFilter, categoryFilter, selectedBranchId, dateFrom, dateTo, debouncedSearch, page]);

  useEffect(() => {
    loadSubmissions();
  }, [loadSubmissions]);

  const handleCreateSubmission = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError(null);
    if (!newTitle.trim() || !newDesc.trim() || !newCity.trim() || !newState.trim()) {
      setCreateError('Title, description, city, and state are required.');
      return;
    }
    setCreating(true);
    try {
      await apiClient.needsOfficer.createSubmission({
        title: newTitle.trim(),
        description: newDesc.trim(),
        branch_id: newBranchId || selectedBranchId || undefined,
        locality: newLocality.trim() || undefined,
        city: newCity.trim(),
        district: newDistrict.trim() || undefined,
        state_province: newState.trim(),
        address_line: newAddress.trim() || undefined,
        urgency: newUrgency,
        category: newCategory,
        affected_families_count: newFamilies ? Number(newFamilies) : undefined,
        affected_people_count: newPeople ? Number(newPeople) : undefined,
        source_of_information: newSourceInfo.trim() || undefined,
      });
      setCreateOpen(false);
      setNewTitle('');
      setNewDesc('');
      setNewLocality('');
      setNewCity('');
      setNewDistrict('');
      setNewState('');
      setNewAddress('');
      setNewFamilies('');
      setNewPeople('');
      setNewSourceInfo('');
      await Promise.all([loadSubmissions(), refreshCounts()]);
    } catch (err) {
      setCreateError(getSafeUserErrorMessage(err, 'Unable to create field submission.'));
    } finally {
      setCreating(false);
    }
  };

  const hasFilters = Boolean(
    statusFilter || urgencyFilter || categoryFilter || dateFrom || dateTo || debouncedSearch
  );
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-slate-900">Field Submissions</h1>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-[10px] font-semibold text-slate-700">
              <Lock className="w-3 h-3" /> Read-Only Source Record
            </span>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Permanent log of original volunteer and field worker reports (duplicates are always
            preserved alongside source evidence).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 self-start">
          <Link
            href="/officer/groups"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold"
          >
            <Layers className="w-3.5 h-3.5 text-teal-600" />
            <span>Assessment Groups</span>
          </Link>
          {context?.can_submit_field_report && (
            <button
              type="button"
              onClick={() => setCreateOpen(true)}
              data-testid="open-create-submission-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-xs"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Record Field Submission</span>
            </button>
          )}
        </div>
      </div>

      {/* Compact Search + Optional Filter Panel */}
      <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="relative flex-1 min-w-[220px] max-w-md">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              aria-label="Search field submissions"
              data-testid="submissions-search-input"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search title, submitter, or locality..."
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowFilters((v) => !v)}
              data-testid="submissions-toggle-filters-btn"
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs font-semibold transition-colors ${
                showFilters || statusFilter || urgencyFilter || categoryFilter || dateFrom || dateTo
                  ? 'bg-teal-50 border-teal-300 text-teal-900'
                  : 'bg-white border-slate-300 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Filters</span>
            </button>
            {hasFilters && (
              <button
                type="button"
                onClick={() => {
                  setStatusFilter('');
                  setUrgencyFilter('');
                  setCategoryFilter('');
                  setDateFrom('');
                  setDateTo('');
                  setSearchInput('');
                }}
                className="text-[11px] font-semibold text-teal-700 hover:underline px-1"
              >
                Clear
              </button>
            )}
          </div>
        </div>

        {showFilters && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 pt-2.5 border-t border-slate-100">
            <select
              aria-label="Filter by status"
              data-testid="submissions-status-filter"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
            >
              <option value="">All Statuses</option>
              {(Object.keys(SUBMISSION_STATUS_LABELS) as FieldSubmissionStatus[]).map((st) => (
                <option key={st} value={st}>
                  {SUBMISSION_STATUS_LABELS[st]}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by urgency"
              data-testid="submissions-urgency-filter"
              value={urgencyFilter}
              onChange={(e) => setUrgencyFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
            >
              <option value="">All Urgencies</option>
              {(Object.keys(URGENCY_LABELS) as NeedUrgency[]).map((u) => (
                <option key={u} value={u}>
                  {URGENCY_LABELS[u]}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by domain"
              data-testid="submissions-category-filter"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
            >
              <option value="">All Domains</option>
              <option value="food_and_nutrition">Food &amp; Nutrition</option>
              <option value="healthcare">Healthcare &amp; Medical</option>
              <option value="disaster_relief">Disaster Relief</option>
              <option value="other">Other</option>
            </select>
            <div className="flex items-center gap-1.5">
              <input
                type="date"
                aria-label="From date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="w-full px-2 py-1.5 text-xs rounded-lg border border-slate-300"
              />
              <input
                type="date"
                aria-label="To date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="w-full px-2 py-1.5 text-xs rounded-lg border border-slate-300"
              />
            </div>
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div
          role="alert"
          className="bg-rose-50 border border-rose-200 rounded-xl p-4 flex items-center justify-between gap-3 text-xs text-rose-800"
        >
          <span className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </span>
          <button
            type="button"
            onClick={loadSubmissions}
            className="px-2.5 py-1 rounded bg-white border border-rose-300 font-semibold"
          >
            Retry
          </button>
        </div>
      )}

      {/* List Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-10 flex flex-col items-center justify-center text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
            <span className="text-xs">Loading field submissions...</span>
          </div>
        ) : items.length === 0 ? (
          <div data-testid="submissions-empty-state" className="p-10 text-center space-y-2">
            <p className="text-sm font-semibold text-slate-800">
              {hasFilters
                ? 'No Field Submissions match the selected filters'
                : 'No Field Submissions received yet'}
            </p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              {hasFilters
                ? 'Try clearing or widening your status, urgency, date range, or search filters.'
                : 'Reports submitted by your NGO volunteers and field workers will appear here for review.'}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                  <th className="py-2.5 px-4">Submission</th>
                  <th className="py-2.5 px-3">Source Reporter</th>
                  <th className="py-2.5 px-3">Branch &amp; Locality</th>
                  <th className="py-2.5 px-3">Matching &amp; Group</th>
                  <th className="py-2.5 px-3">Urgency</th>
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3 text-right">Files</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {items.map((item) => (
                  <tr
                    key={item.id}
                    data-testid={`submission-row-${item.id}`}
                    className="hover:bg-slate-50/80 transition-colors"
                  >
                    <td className="py-3 px-4 max-w-xs">
                      <Link
                        href={`/officer/submissions/${item.id}`}
                        className="font-semibold text-slate-900 hover:text-teal-700 block truncate"
                      >
                        {item.title}
                      </Link>
                      <p className="text-[11px] text-slate-500 truncate mt-0.5">
                        {item.short_description}
                      </p>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <p className="font-medium text-slate-800">{item.submitter_name}</p>
                      {item.submitter_membership_ref && (
                        <p className="text-[10px] text-slate-400">
                          ID: {item.submitter_membership_ref}
                        </p>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      <p className="text-slate-800 font-medium">
                        {item.branch_name || 'Organization HQ'}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {[item.locality, item.pin_code ? `PIN ${item.pin_code}` : null, item.district || item.city]
                          .filter(Boolean)
                          .join(', ')}
                      </p>
                      {item.landmark && (
                        <p className="text-[10px] text-slate-400 truncate max-w-[180px]">
                          Landmark: {item.landmark}
                        </p>
                      )}
                    </td>
                    <td className="py-3 px-3 space-y-1">
                      <div className="flex flex-wrap items-center gap-1">
                        {item.matching_status && (
                          <span
                            className={`inline-flex px-1.5 py-0.5 rounded-full border text-[10px] font-semibold ${MATCHING_STATUS_STYLES[item.matching_status]}`}
                          >
                            {MATCHING_STATUS_LABELS[item.matching_status]}
                          </span>
                        )}
                        {(item.suggested_match_count ?? 0) > 0 && (
                          <Link
                            href={`/officer/submissions/${item.id}`}
                            className="inline-flex px-1.5 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-semibold hover:bg-amber-100"
                          >
                            {item.suggested_match_count} match
                            {item.suggested_match_count === 1 ? '' : 'es'}
                          </Link>
                        )}
                      </div>
                      {item.assessment_groups && item.assessment_groups.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {item.assessment_groups.map((grp) => (
                            <Link
                              key={grp.id}
                              href={`/officer/groups/${grp.id}`}
                              data-testid={`submission-group-link-${grp.id}`}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-teal-50 border border-teal-200 text-teal-800 text-[11px] font-medium hover:bg-teal-100"
                            >
                              <Layers className="w-3 h-3 shrink-0" />
                              <span className="truncate max-w-[140px]">{grp.title}</span>
                            </Link>
                          ))}
                        </div>
                      ) : (
                        <span className="text-[11px] text-slate-400">Ungrouped</span>
                      )}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[item.urgency]}`}
                      >
                        {URGENCY_LABELS[item.urgency]}
                      </span>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap text-slate-600">
                      {formatOfficerDate(item.submitted_at)}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-semibold ${SUBMISSION_STATUS_STYLES[item.status]}`}
                      >
                        {SUBMISSION_STATUS_LABELS[item.status]}
                      </span>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap text-right">
                      <span className="inline-flex items-center gap-1 text-slate-600 font-medium">
                        <Paperclip className="w-3.5 h-3.5 text-slate-400" />
                        {item.attachment_count}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {total > PAGE_SIZE && (
          <div className="px-4 py-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs text-slate-600">
            <span>
              Showing {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {total}
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={page === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white disabled:opacity-40"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                Prev
              </button>
              <span className="px-2">
                Page {page + 1} / {totalPages}
              </span>
              <button
                type="button"
                disabled={page + 1 >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white disabled:opacity-40"
              >
                Next
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Create Submission Modal */}
      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Record Field Submission"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-xl max-h-[90vh] overflow-y-auto">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Record Field Submission</h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCreateSubmission} className="p-5 space-y-3.5 text-xs">
              {createError && (
                <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800">
                  {createError}
                </div>
              )}
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Title *</label>
                <input
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Short summary of ground report"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Description *</label>
                <textarea
                  required
                  rows={3}
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  placeholder="Detailed field observations and situation report..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Domain *</label>
                  <select
                    value={newCategory}
                    onChange={(e) => setNewCategory(e.target.value as NeedCategory)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                  >
                    <option value="food_and_nutrition">Food &amp; Nutrition</option>
                    <option value="healthcare">Healthcare &amp; Medical</option>
                    <option value="disaster_relief">Disaster Relief</option>
                    <option value="other">Other</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Urgency *</label>
                  <select
                    value={newUrgency}
                    onChange={(e) => setNewUrgency(e.target.value as NeedUrgency)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                  >
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </div>
                {context && context.accessible_branches.length > 0 && (
                  <div>
                    <label className="block font-semibold text-slate-700 mb-1">Branch</label>
                    <select
                      value={newBranchId || selectedBranchId}
                      onChange={(e) => setNewBranchId(e.target.value)}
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
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Locality</label>
                  <input
                    type="text"
                    value={newLocality}
                    onChange={(e) => setNewLocality(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">City *</label>
                  <input
                    type="text"
                    required
                    value={newCity}
                    onChange={(e) => setNewCity(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">State *</label>
                  <input
                    type="text"
                    required
                    value={newState}
                    onChange={(e) => setNewState(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">District</label>
                  <input
                    type="text"
                    value={newDistrict}
                    onChange={(e) => setNewDistrict(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Address (Private)
                  </label>
                  <input
                    type="text"
                    value={newAddress}
                    onChange={(e) => setNewAddress(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Affected Families
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={newFamilies}
                    onChange={(e) => setNewFamilies(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Affected People
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={newPeople}
                    onChange={(e) => setNewPeople(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">
                    Source of Info
                  </label>
                  <input
                    type="text"
                    value={newSourceInfo}
                    onChange={(e) => setNewSourceInfo(e.target.value)}
                    placeholder="e.g. Ward visit"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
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
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  {creating ? 'Saving...' : 'Save Submission'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default function OfficerSubmissionsPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
        </div>
      }
    >
      <OfficerSubmissionsContent />
    </Suspense>
  );
}
