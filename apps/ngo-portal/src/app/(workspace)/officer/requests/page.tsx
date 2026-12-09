'use client';

import React, { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Clock,
  Eye,
  Flame,
  HelpCircle,
  Loader2,
  MapPin,
  MinusCircle,
  Paperclip,
  RefreshCw,
  Search,
  Sparkles,
  UserCheck,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedCategory,
  type NeedDistributionMode,
  type NeedRequestStatusFilter,
  type NeedUrgency,
  type OfficerNeedRequestListItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  formatCategoryLabel,
  formatNeedDate,
  formatNeedLocation,
  getUrgencyStyle,
} from '@/components/needs/needs-utils';
import { NeedRequestReviewActions } from '@/components/needs/NeedRequestReviewActions';

const PAGE_SIZE = 20;

const STATUS_TABS: Array<{ key: NeedRequestStatusFilter; label: string }> = [
  { key: 'all', label: 'All' },
  { key: 'pending_review', label: 'Pending Review' },
  { key: 'inquiry_requested', label: 'Inquiry Requested' },
  { key: 'accepted', label: 'Accepted' },
  { key: 'invalid', label: 'Invalid / Rejected' },
];

function renderUrgencyBadge(urgency: NeedUrgency) {
  const Icon =
    urgency === 'critical'
      ? AlertOctagon
      : urgency === 'high'
        ? Flame
        : urgency === 'medium'
          ? Clock
          : MinusCircle;
  const label =
    urgency === 'critical'
      ? 'Critical'
      : urgency === 'high'
        ? 'High'
        : urgency === 'medium'
          ? 'Moderate'
          : 'Low';

  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border text-[11px] font-bold ${getUrgencyStyle(
        urgency
      )}`}
    >
      <Icon className="w-3 h-3 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

function renderStatusBadge(item: OfficerNeedRequestListItem) {
  if (item.verification_status === 'rejected') {
    return (
      <span className="px-2.5 py-0.5 rounded-full border text-[11px] font-semibold bg-rose-50 text-rose-800 border-rose-200">
        Invalid / Rejected
      </span>
    );
  }
  if (item.verification_status === 'inquiry_requested') {
    return (
      <span className="px-2.5 py-0.5 rounded-full border text-[11px] font-semibold bg-amber-50 text-amber-900 border-amber-200">
        Inquiry Requested
      </span>
    );
  }
  if (item.claimed_by_my_organization) {
    return (
      <span className="px-2.5 py-0.5 rounded-full border text-[11px] font-semibold bg-emerald-50 text-emerald-800 border-emerald-200">
        Accepted by Your NGO
      </span>
    );
  }
  if (item.is_occupied_by_other_ngo) {
    return (
      <span className="px-2.5 py-0.5 rounded-full border text-[11px] font-semibold bg-slate-100 text-slate-700 border-slate-300">
        Accepted by Another NGO
      </span>
    );
  }
  return (
    <span className="px-2.5 py-0.5 rounded-full border text-[11px] font-semibold bg-sky-50 text-sky-800 border-sky-200">
      Pending Review
    </span>
  );
}

function OfficerNeedRequestsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { context, selectedBranchId, refreshCounts } = useOfficerWorkspace();

  const initialStatus =
    (searchParams?.get('status') as NeedRequestStatusFilter | null) || 'all';
  const [statusFilter, setStatusFilter] = useState<NeedRequestStatusFilter>(
    STATUS_TABS.some((t) => t.key === initialStatus) ? initialStatus : 'all'
  );
  const [urgencyFilter, setUrgencyFilter] = useState<string>('');
  const [categoryFilter, setCategoryFilter] = useState<string>('');
  const [distributionFilter, setDistributionFilter] = useState<string>('');
  const [searchInput, setSearchInput] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [page, setPage] = useState(0);

  const [items, setItems] = useState<OfficerNeedRequestListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [pendingCount, setPendingCount] = useState(0);
  const [inquiryCount, setInquiryCount] = useState(0);
  const [acceptedCount, setAcceptedCount] = useState(0);
  const [invalidCount, setInvalidCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
      setPage(0);
    }, 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    setPage(0);
  }, [statusFilter, urgencyFilter, categoryFilter, distributionFilter]);

  const loadRequests = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listRequests({
        status: statusFilter,
        urgency: (urgencyFilter as NeedUrgency) || undefined,
        category: (categoryFilter as NeedCategory) || undefined,
        distribution_mode:
          (distributionFilter as NeedDistributionMode) || undefined,
        search: debouncedSearch || undefined,
        skip: page * PAGE_SIZE,
        limit: PAGE_SIZE,
      });
      setItems(res.items || []);
      setTotal(res.total ?? 0);
      setPendingCount(res.pending_review_count ?? 0);
      setInquiryCount(res.inquiry_requested_count ?? 0);
      setAcceptedCount(res.accepted_count ?? 0);
      setInvalidCount(res.invalid_count ?? 0);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load Need Requests right now. Please retry.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [
    statusFilter,
    urgencyFilter,
    categoryFilter,
    distributionFilter,
    debouncedSearch,
    page,
  ]);

  useEffect(() => {
    void loadRequests();
  }, [loadRequests]);

  const handleRefreshAll = useCallback(async () => {
    await Promise.all([loadRequests(), refreshCounts()]);
  }, [loadRequests, refreshCounts]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const countForTab = (key: NeedRequestStatusFilter): number | null => {
    switch (key) {
      case 'pending_review':
        return pendingCount;
      case 'inquiry_requested':
        return inquiryCount;
      case 'accepted':
        return acceptedCount;
      case 'invalid':
        return invalidCount;
      default:
        return pendingCount + inquiryCount + acceptedCount + invalidCount;
    }
  };

  return (
    <div className="space-y-5" data-testid="officer-need-requests-page">
      {/* Breadcrumb & Header */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <nav
            aria-label="Breadcrumb"
            className="text-[11px] font-medium text-slate-500 flex items-center gap-1.5"
          >
            <Link href="/officer/overview" className="hover:text-teal-700">
              Officer Overview
            </Link>
            <span aria-hidden="true">/</span>
            <span className="text-slate-800 font-semibold">Need Requests</span>
          </nav>
          <div className="flex flex-wrap items-center gap-2">
            <ClipboardList className="w-5 h-5 text-teal-600 shrink-0" />
            <h1 className="text-xl font-bold text-slate-900">Need Requests</h1>
            {!loading && !error && pendingCount > 0 && (
              <span
                data-testid="need-requests-pending-badge"
                className="px-2.5 py-0.5 rounded-full bg-amber-100 border border-amber-300 text-amber-900 text-[11px] font-bold"
              >
                {pendingCount} pending triage
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500">
            Incoming reports from Independent Field Reporters and Social Workers ranked by
            urgency (Critical → High → Moderate → Low). Accepting a request starts it inside
            Field Submissions for verification, assessment grouping, draft creation, and human
            approval.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => void handleRefreshAll()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          <Link
            href="/officer/submissions"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
          >
            <span>Open Field Submissions</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {actionBanner && (
        <div
          role="status"
          data-testid="need-requests-success-banner"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 flex items-center justify-between gap-3 text-xs text-emerald-900"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span className="font-medium">{actionBanner}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionBanner(null)}
            aria-label="Dismiss notification"
            className="text-emerald-700 hover:text-emerald-900"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Status Tabs & Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3">
        <div
          role="tablist"
          aria-label="Filter Need Requests by review status"
          className="flex flex-wrap items-center gap-1.5"
        >
          {STATUS_TABS.map((tab) => {
            const active = statusFilter === tab.key;
            const count = countForTab(tab.key);
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`need-requests-tab-${tab.key}`}
                onClick={() => setStatusFilter(tab.key)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  active
                    ? 'bg-slate-900 text-white border-slate-900'
                    : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                }`}
              >
                <span>{tab.label}</span>
                {count !== null && (
                  <span
                    className={`px-1.5 py-0.2 rounded-full text-[10px] font-bold ${
                      active
                        ? 'bg-white/20 text-white'
                        : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              aria-label="Search need requests"
              data-testid="need-requests-search-input"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search title, locality, city, or PIN..."
              className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <select
            aria-label="Filter by urgency"
            data-testid="need-requests-urgency-filter"
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-700"
          >
            <option value="">All Urgencies</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Moderate</option>
            <option value="low">Low</option>
          </select>
          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-700"
          >
            <option value="">All Categories</option>
            <option value="food_and_nutrition">Food &amp; Nutrition</option>
            <option value="healthcare">Healthcare &amp; Medical</option>
            <option value="disaster_relief">Disaster Relief</option>
            <option value="housing_and_shelter">Housing &amp; Shelter</option>
            <option value="education">Education</option>
            <option value="child_welfare">Child Welfare</option>
            <option value="community_development">Community Development</option>
            <option value="environment">Environment</option>
            <option value="other">Other</option>
          </select>
          <select
            aria-label="Filter by distribution target"
            value={distributionFilter}
            onChange={(e) => setDistributionFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-700"
          >
            <option value="">All Distribution Targets</option>
            <option value="specific_ngo">Routed to Your NGO</option>
            <option value="all_eligible_ngos">Shared Across All Eligible NGOs</option>
          </select>
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div
          role="status"
          data-testid="need-requests-loading"
          className="bg-white rounded-xl border border-slate-200 p-12 flex flex-col items-center justify-center text-center space-y-2"
        >
          <Loader2 className="w-6 h-6 text-teal-600 animate-spin" />
          <p className="text-xs font-medium text-slate-600">
            Loading incoming Need Requests...
          </p>
        </div>
      ) : error ? (
        <div
          role="alert"
          data-testid="need-requests-error"
          className="bg-rose-50 border border-rose-200 rounded-xl p-4 flex items-center justify-between gap-3 text-xs text-rose-900"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={() => void handleRefreshAll()}
            className="px-3 py-1.5 rounded-lg bg-white border border-rose-300 font-semibold text-rose-800 shrink-0"
          >
            Retry
          </button>
        </div>
      ) : items.length === 0 ? (
        <div
          data-testid="need-requests-empty"
          className="bg-white rounded-xl border border-slate-200 p-12 text-center space-y-2"
        >
          <ClipboardList className="w-8 h-8 text-slate-400 mx-auto" />
          <h2 className="text-base font-bold text-slate-900">
            No Need Requests match this view
          </h2>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Incoming reports submitted by Independent Field Reporters or Independent Social
            Workers will appear here prioritized by urgency.
          </p>
        </div>
      ) : (
        <div className="space-y-4" data-testid="need-requests-list">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {items.map((item) => (
              <article
                key={item.id}
                data-testid={`need-request-card-${item.id}`}
                className="bg-white rounded-xl border border-slate-200 p-4 sm:p-5 shadow-xs flex flex-col justify-between gap-4"
              >
                <div className="space-y-2.5 min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {renderUrgencyBadge(item.urgency)}
                    {renderStatusBadge(item)}
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 text-[11px] font-semibold">
                      <UserCheck className="w-3 h-3 shrink-0" />
                      <span>
                        {item.source_label} · {item.reporter_reference}
                      </span>
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200 text-[11px] font-medium">
                      {item.distribution_mode === 'specific_ngo'
                        ? 'Specific NGO'
                        : 'All Eligible NGOs'}
                    </span>
                  </div>

                  <Link
                    href={`/officer/requests/${item.id}`}
                    className="block group focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 rounded"
                  >
                    <h2 className="text-base font-bold text-slate-900 group-hover:text-teal-700 transition-colors break-words">
                      {item.title}
                    </h2>
                  </Link>

                  <p className="text-xs text-slate-600 line-clamp-2 break-words">
                    {item.short_description}
                  </p>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
                    <span className="font-medium text-slate-700">
                      {formatCategoryLabel(item.category)}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-3 h-3 text-slate-400 shrink-0" />
                      <span>{formatNeedLocation(item)}</span>
                    </span>
                    {item.has_gps && (
                      <span className="text-teal-700 font-medium">GPS attached</span>
                    )}
                    {item.evidence_count > 0 && (
                      <span className="inline-flex items-center gap-1 text-slate-700 font-medium">
                        <Paperclip className="w-3 h-3" />
                        <span>
                          {item.evidence_count} evidence file
                          {item.evidence_count === 1 ? '' : 's'}
                        </span>
                      </span>
                    )}
                    {item.ai_assisted && (
                      <span className="inline-flex items-center gap-1 text-indigo-700 font-medium">
                        <Sparkles className="w-3 h-3" />
                        <span>AI-assisted intake</span>
                      </span>
                    )}
                    <span>Submitted {formatNeedDate(item.created_at)}</span>
                  </div>

                  {item.inquiry_message && (
                    <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900 space-y-1">
                      <p className="font-semibold flex items-center gap-1">
                        <HelpCircle className="w-3.5 h-3.5 shrink-0" />
                        <span>Inquiry: {item.inquiry_message}</span>
                      </p>
                      {item.inquiry_response && (
                        <p className="text-emerald-900 font-medium">
                          Reporter Response: {item.inquiry_response}
                        </p>
                      )}
                    </div>
                  )}

                  {(item.review_flags?.length ?? 0) > 0 && (
                    <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-[11px] text-slate-700 space-y-1">
                      {(item.review_flags ?? []).map((rf) => (
                        <p key={rf.code} className="flex items-start gap-1.5">
                          <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                          <span>
                            <strong>{rf.label}:</strong> {rf.detail}
                          </span>
                        </p>
                      ))}
                    </div>
                  )}
                </div>

                <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/officer/requests/${item.id}`}
                      data-testid={`inspect-need-request-link-${item.id}`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      <span>Inspect Details</span>
                    </Link>

                    {item.claimed_by_my_organization && item.accepted_field_submission_id && (
                      <Link
                        href={`/officer/submissions/${item.accepted_field_submission_id}`}
                        data-testid={`open-accepted-submission-link-${item.id}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                      >
                        <span>Open Field Submission</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    )}
                  </div>

                  <NeedRequestReviewActions
                    request={item}
                    branches={context?.accessible_branches || []}
                    defaultBranchId={selectedBranchId}
                    onRefresh={handleRefreshAll}
                    onActionSuccess={(msg) => setActionBanner(msg)}
                    onAcceptedNavigate={(subId) => {
                      router.push(`/officer/submissions/${subId}`);
                    }}
                    compact
                  />
                </div>
              </article>
            ))}
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-between text-xs text-slate-600 bg-white rounded-xl border border-slate-200 px-4 py-3">
              <span>
                Showing {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of{' '}
                {total}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white disabled:opacity-40"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                  Prev
                </button>
                <span>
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
      )}
    </div>
  );
}

export default function OfficerNeedRequestsPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
        </div>
      }
    >
      <OfficerNeedRequestsContent />
    </Suspense>
  );
}
