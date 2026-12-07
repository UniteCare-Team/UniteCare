'use client';

import React from 'react';
import Link from 'next/link';
import {
  ChevronLeft,
  ChevronRight,
  Copy,
  Loader2,
  MapPin,
  Paperclip,
  PhoneCall,
  Search,
  Utensils,
  Stethoscope,
} from 'lucide-react';
import type {
  DuplicateReviewState,
  FieldSubmissionListItem,
  FieldSubmissionStatus,
  NeedCategory,
  NeedUrgency,
  SubmissionVerificationState,
} from '@unitecare/api-client';
import {
  CATEGORY_LABELS,
  SUBMISSION_STATUS_LABELS,
  SUBMISSION_STATUS_STYLES,
  TRIAGE_PRIORITY_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  VERIFICATION_STATE_LABELS,
  formatOfficerDate,
} from './officer-utils';

export interface TriageQueueFilters {
  search: string;
  category: string;
  urgency: string;
  status: string;
  verification_state: string;
  duplicate_review_state: string;
  sort_by: 'triage_priority' | 'urgency' | 'submitted_at' | 'updated_at';
}

export interface NeedsTriageQueuePaneProps {
  items: FieldSubmissionListItem[];
  total: number;
  page: number;
  pageSize: number;
  loading: boolean;
  error: string | null;
  selectedId: string | null;
  filters: TriageQueueFilters;
  onFiltersChange: (next: Partial<TriageQueueFilters>) => void;
  onResetFilters: () => void;
  onPageChange: (nextPage: number) => void;
  onSelect: (submissionId: string) => void;
  onRetry: () => void;
}

export function NeedsTriageQueuePane({
  items,
  total,
  page,
  pageSize,
  loading,
  error,
  selectedId,
  filters,
  onFiltersChange,
  onResetFilters,
  onPageChange,
  onSelect,
  onRetry,
}: NeedsTriageQueuePaneProps) {
  const hasFilters = Boolean(
    filters.search ||
      filters.category ||
      filters.urgency ||
      filters.status ||
      filters.verification_state ||
      filters.duplicate_review_state
  );
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <aside
      data-testid="officer-triage-queue-pane"
      className="bg-white rounded-xl border border-slate-200 shadow-xs flex flex-col overflow-hidden"
    >
      <div className="px-3.5 py-3 border-b border-slate-200 space-y-2.5 bg-slate-50/60">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
              Needs Queue &amp; Triage
            </h2>
            <p className="text-[11px] text-slate-500">
              {total} {total === 1 ? 'report' : 'reports'} in scope
            </p>
          </div>
          {hasFilters && (
            <button
              type="button"
              onClick={onResetFilters}
              className="text-[11px] font-semibold text-teal-700 hover:underline"
            >
              Reset
            </button>
          )}
        </div>

        {/* Search */}
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={filters.search}
            onChange={(e) => onFiltersChange({ search: e.target.value })}
            data-testid="queue-search-input"
            aria-label="Search triage queue"
            placeholder="Search locality, title, or reporter..."
            className="w-full pl-8 pr-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>

        {/* Domain quick pills */}
        <div className="flex flex-wrap gap-1.5">
          {[
            { label: 'All Domains', value: '' },
            { label: 'Food & Nutrition', value: 'food_and_nutrition' },
            { label: 'Healthcare', value: 'healthcare' },
          ].map((opt) => (
            <button
              key={opt.label}
              type="button"
              onClick={() => onFiltersChange({ category: opt.value })}
              data-testid={`queue-domain-pill-${opt.value || 'all'}`}
              className={`px-2 py-1 rounded-md text-[11px] font-semibold border transition-colors ${
                filters.category === opt.value
                  ? 'bg-teal-600 text-white border-teal-600'
                  : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {/* Compact multi-filter row */}
        <div className="grid grid-cols-2 gap-1.5">
          <select
            aria-label="Filter by urgency"
            data-testid="queue-urgency-filter"
            value={filters.urgency}
            onChange={(e) => onFiltersChange({ urgency: e.target.value })}
            className="px-2 py-1 text-[11px] rounded-md border border-slate-300 bg-white"
          >
            <option value="">All Urgencies</option>
            {(Object.keys(URGENCY_LABELS) as NeedUrgency[]).map((u) => (
              <option key={u} value={u}>
                {URGENCY_LABELS[u]}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by submission status"
            data-testid="queue-status-filter"
            value={filters.status}
            onChange={(e) => onFiltersChange({ status: e.target.value })}
            className="px-2 py-1 text-[11px] rounded-md border border-slate-300 bg-white"
          >
            <option value="">All Statuses</option>
            {(Object.keys(SUBMISSION_STATUS_LABELS) as FieldSubmissionStatus[]).map((st) => (
              <option key={st} value={st}>
                {SUBMISSION_STATUS_LABELS[st]}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by verification state"
            data-testid="queue-verification-filter"
            value={filters.verification_state}
            onChange={(e) => onFiltersChange({ verification_state: e.target.value })}
            className="px-2 py-1 text-[11px] rounded-md border border-slate-300 bg-white"
          >
            <option value="">All Verification States</option>
            {(Object.keys(VERIFICATION_STATE_LABELS) as SubmissionVerificationState[]).map(
              (v) => (
                <option key={v} value={v}>
                  {VERIFICATION_STATE_LABELS[v]}
                </option>
              )
            )}
          </select>

          <select
            aria-label="Sort triage queue"
            data-testid="queue-sort-select"
            value={filters.sort_by}
            onChange={(e) =>
              onFiltersChange({
                sort_by: e.target.value as TriageQueueFilters['sort_by'],
              })
            }
            className="px-2 py-1 text-[11px] rounded-md border border-slate-300 bg-white font-medium"
          >
            <option value="triage_priority">Sort: Triage Priority</option>
            <option value="urgency">Sort: Urgency</option>
            <option value="submitted_at">Sort: Newest Submitted</option>
            <option value="updated_at">Sort: Recently Updated</option>
          </select>
        </div>

        <select
          aria-label="Filter by duplicate review state"
          data-testid="queue-duplicate-filter"
          value={filters.duplicate_review_state}
          onChange={(e) =>
            onFiltersChange({ duplicate_review_state: e.target.value as DuplicateReviewState | '' })
          }
          className="w-full px-2 py-1 text-[11px] rounded-md border border-slate-300 bg-white"
        >
          <option value="">All Duplicate Review States</option>
          <option value="pending_review">Duplicate Review Pending</option>
          <option value="cleared">Confirmed Unique</option>
          <option value="merged">Merged Duplicates</option>
          <option value="kept_separate">Kept Separate</option>
        </select>
      </div>

      {/* Queue List */}
      <div className="divide-y divide-slate-100 max-h-[680px] overflow-y-auto">
        {loading && items.length === 0 ? (
          <div className="p-8 flex flex-col items-center justify-center text-slate-500">
            <Loader2 className="w-5 h-5 animate-spin text-teal-600 mb-1.5" />
            <span className="text-xs">Loading queue...</span>
          </div>
        ) : error ? (
          <div className="p-4 text-xs text-rose-700 space-y-2">
            <p>{error}</p>
            <button
              type="button"
              onClick={onRetry}
              className="px-2.5 py-1 rounded border border-rose-300 bg-rose-50 font-semibold"
            >
              Retry
            </button>
          </div>
        ) : items.length === 0 ? (
          <div data-testid="queue-empty-state" className="p-6 text-center space-y-1.5">
            <p className="text-xs font-semibold text-slate-800">
              {hasFilters ? 'No reports match current filters' : 'No field reports in queue'}
            </p>
            <p className="text-[11px] text-slate-500">
              {hasFilters
                ? 'Try resetting filters or selecting another branch.'
                : 'Field reports submitted by your NGO staff will appear here.'}
            </p>
          </div>
        ) : (
          items.map((item) => {
            const isSelected = item.id === selectedId;
            const cat = (item.category || 'other') as NeedCategory;
            const priorityLabel = item.triage_priority_label || 'Standard';

            return (
              <div
                key={item.id}
                data-testid={`queue-card-${item.id}`}
                onClick={() => onSelect(item.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onSelect(item.id);
                  }
                }}
                className={`p-3 cursor-pointer transition-colors border-l-4 ${
                  isSelected
                    ? 'bg-teal-50/70 border-l-teal-600'
                    : 'bg-white border-l-transparent hover:bg-slate-50'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1">
                    <span
                      className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${
                        TRIAGE_PRIORITY_STYLES[priorityLabel] || TRIAGE_PRIORITY_STYLES.Standard
                      }`}
                    >
                      {priorityLabel}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${URGENCY_STYLES[item.urgency]}`}
                    >
                      {URGENCY_LABELS[item.urgency]}
                    </span>
                    <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px] font-medium">
                      {cat === 'food_and_nutrition' && (
                        <Utensils className="w-2.5 h-2.5 text-amber-600" />
                      )}
                      {cat === 'healthcare' && (
                        <Stethoscope className="w-2.5 h-2.5 text-rose-600" />
                      )}
                      <span>{CATEGORY_LABELS[cat] || 'General'}</span>
                    </span>
                  </div>
                  <Link
                    href={`/officer/submissions/${item.id}`}
                    onClick={(e) => e.stopPropagation()}
                    className="text-[10px] font-semibold text-teal-700 hover:underline shrink-0"
                  >
                    Open Page
                  </Link>
                </div>

                <h3 className="text-xs font-bold text-slate-900 mt-1.5 line-clamp-1">
                  {item.title}
                </h3>
                <p className="text-[11px] text-slate-500 mt-0.5 line-clamp-2">
                  {item.beneficiary_alias ? `${item.beneficiary_alias} • ` : ''}
                  {item.locality || item.city}
                  {item.branch_name ? ` (${item.branch_name})` : ''}
                </p>

                <div className="flex flex-wrap items-center justify-between gap-1.5 mt-2 text-[10px] text-slate-500">
                  <span
                    className={`px-1.5 py-0.5 rounded-full border font-semibold ${SUBMISSION_STATUS_STYLES[item.status]}`}
                  >
                    {SUBMISSION_STATUS_LABELS[item.status]}
                  </span>
                  <div className="flex items-center gap-2">
                    {item.attachment_count > 0 && (
                      <span className="inline-flex items-center gap-0.5">
                        <Paperclip className="w-2.5 h-2.5" />
                        {item.attachment_count}
                      </span>
                    )}
                    {(item.geo_attachment_count || 0) > 0 && (
                      <span className="inline-flex items-center gap-0.5 text-teal-700">
                        <MapPin className="w-2.5 h-2.5" />
                        {item.geo_attachment_count}
                      </span>
                    )}
                    {(item.contact_log_count || 0) > 0 && (
                      <span className="inline-flex items-center gap-0.5 text-indigo-700">
                        <PhoneCall className="w-2.5 h-2.5" />
                        {item.contact_log_count}
                      </span>
                    )}
                    {(item.potential_duplicate_count || 0) > 0 && (
                      <span className="inline-flex items-center gap-0.5 px-1 py-0.5 rounded bg-amber-100 text-amber-900 font-semibold">
                        <Copy className="w-2.5 h-2.5" />
                        {item.potential_duplicate_count} dup?
                      </span>
                    )}
                    <span>{formatOfficerDate(item.submitted_at)}</span>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Pagination */}
      {total > pageSize && (
        <div className="px-3 py-2 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-[11px] text-slate-600">
          <span>
            Page {page + 1} / {totalPages}
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={page <= 0}
              onClick={() => onPageChange(page - 1)}
              className="p-1 rounded border border-slate-300 bg-white disabled:opacity-40"
              aria-label="Previous queue page"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              disabled={page + 1 >= totalPages}
              onClick={() => onPageChange(page + 1)}
              className="p-1 rounded border border-slate-300 bg-white disabled:opacity-40"
              aria-label="Next queue page"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      )}
    </aside>
  );
}
