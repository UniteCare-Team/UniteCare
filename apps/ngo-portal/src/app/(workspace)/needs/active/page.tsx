'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import {
  ClipboardCheck,
  HeartHandshake,
  MapPin,
  Calendar,
  Users,
  RefreshCw,
  AlertCircle,
  Loader2,
  ArrowRight,
  Search,
  Play,
  CheckCircle2,
  SlidersHorizontal,
  X,
  Building2,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ActiveNeedItem,
  type ActiveNeedsListResponse,
  type CollaborationStatus,
} from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import {
  formatCategoryLabel,
  formatCollaborationStatusLabel,
  formatNeedDate,
  formatNeedLocation,
  formatNeedStatusLabel,
  formatUrgencyLabel,
  getCollaborationStatusStyle,
  getNeedStatusStyle,
  getUrgencyStyle,
} from '@/components/needs/needs-utils';

type ActiveStatusFilter = '' | 'accepted' | 'in_progress' | 'completed';

export default function MyActiveNeedsPage() {
  const { refreshDashboard } = useAuth();
  const { t } = useLanguage();

  const [items, setItems] = useState<ActiveNeedItem[]>([]);
  const [total, setTotal] = useState(0);
  const [countsByStatus, setCountsByStatus] = useState<Record<string, number>>({
    accepted: 0,
    in_progress: 0,
    completed: 0,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [statusFilter, setStatusFilter] = useState<ActiveStatusFilter>('');
  const [searchInput, setSearchInput] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');

  // Mutation states
  const [mutatingId, setMutatingId] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Progress update modal state
  const [progressTarget, setProgressTarget] = useState<ActiveNeedItem | null>(null);
  const [progressPercent, setProgressPercent] = useState<number>(0);
  const [progressNotes, setProgressNotes] = useState<string>('');
  const [savingProgress, setSavingProgress] = useState(false);
  const [progressModalError, setProgressModalError] = useState<string | null>(null);

  const hasActiveFilters = Boolean(statusFilter || appliedSearch.trim());
  const totalCommitmentsAllStatuses =
    (countsByStatus.accepted ?? 0) +
    (countsByStatus.in_progress ?? 0) +
    (countsByStatus.completed ?? 0);

  const loadActiveNeeds = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response: ActiveNeedsListResponse = await apiClient.needs.listActive({
        status: (statusFilter || undefined) as CollaborationStatus | undefined,
        search: appliedSearch.trim() || undefined,
        limit: 50,
      });
      setItems(response.items || []);
      setTotal(response.total ?? response.items.length);
      if (response.counts_by_status) {
        setCountsByStatus(response.counts_by_status);
      }
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load your active needs right now. Please try again.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [statusFilter, appliedSearch]);

  useEffect(() => {
    loadActiveNeeds();
  }, [loadActiveNeeds]);

  const handleStatusTransition = async (
    item: ActiveNeedItem,
    nextStatus: CollaborationStatus
  ) => {
    setMutatingId(item.collaboration.id);
    setActionError(null);
    setActionBanner(null);
    try {
      await apiClient.needs.updateCollaboration(item.need.id, item.collaboration.id, {
        status: nextStatus,
        ...(nextStatus === 'completed' ? { progress_percent: 100 } : {}),
      });
      setActionBanner(
        nextStatus === 'in_progress'
          ? `Started work on your NGO's contribution for "${item.need.title}".`
          : `Marked your NGO's contribution for "${item.need.title}" as completed.`
      );
      await loadActiveNeeds();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(
          err,
          'Unable to update your contribution status. Please try again.'
        )
      );
    } finally {
      setMutatingId(null);
    }
  };

  const openProgressModal = (item: ActiveNeedItem) => {
    setProgressTarget(item);
    setProgressPercent(item.collaboration.progress_percent ?? 0);
    setProgressNotes(item.collaboration.progress_notes ?? '');
    setProgressModalError(null);
  };

  const handleSaveProgress = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!progressTarget) return;
    setSavingProgress(true);
    setProgressModalError(null);
    try {
      await apiClient.needs.updateCollaboration(
        progressTarget.need.id,
        progressTarget.collaboration.id,
        {
          progress_percent: progressPercent,
          progress_notes: progressNotes.trim() || null,
        }
      );
      setActionBanner(
        `Updated progress for your NGO's contribution on "${progressTarget.need.title}".`
      );
      setProgressTarget(null);
      await loadActiveNeeds();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setProgressModalError(
        getSafeUserErrorMessage(err, 'Unable to save progress update.')
      );
    } finally {
      setSavingProgress(false);
    }
  };

  const statusTabs: Array<{ key: ActiveStatusFilter; label: string; count: number }> = [
    { key: '', label: 'All Commitments', count: totalCommitmentsAllStatuses },
    { key: 'accepted', label: 'Accepted', count: countsByStatus.accepted ?? 0 },
    { key: 'in_progress', label: 'In Progress', count: countsByStatus.in_progress ?? 0 },
    { key: 'completed', label: 'Completed', count: countsByStatus.completed ?? 0 },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="my-active-needs-page">
      {/* Header */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <ClipboardCheck className="w-5 h-5 text-teal-600" />
            <h1 className="text-2xl font-bold text-slate-900">
              {t.nav_active_needs || 'My Active Needs'}
            </h1>
            {!loading && !error && (
              <span
                data-testid="active-needs-total-badge"
                className="px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200 text-xs font-bold"
              >
                {total} shown
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500">
            Track community needs where your organization has an approved commitment. Pending
            collaboration requests remain in the Need Pool until approved.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={loadActiveNeeds}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
          <Link
            href="/needs/pool"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <HeartHandshake className="w-3.5 h-3.5" />
            <span>Open Need Pool</span>
          </Link>
        </div>
      </div>

      {/* Feedback Alerts */}
      {actionBanner && (
        <div
          role="status"
          data-testid="active-needs-success-banner"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center justify-between gap-3 text-xs text-emerald-900"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span className="font-medium">{actionBanner}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionBanner(null)}
            aria-label="Dismiss notification"
          >
            <X className="w-4 h-4 text-emerald-700" />
          </button>
        </div>
      )}

      {actionError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex items-center justify-between gap-3 text-xs text-rose-900"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
            <span>{actionError}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionError(null)}
            aria-label="Dismiss error"
          >
            <X className="w-4 h-4 text-rose-700" />
          </button>
        </div>
      )}

      {/* Status Filter Tabs + Search */}
      <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div
          role="tablist"
          aria-label="Filter by NGO contribution status"
          className="flex flex-wrap items-center gap-2"
        >
          {statusTabs.map((tab) => {
            const active = statusFilter === tab.key;
            return (
              <button
                key={tab.key || 'all'}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`active-needs-tab-${tab.key || 'all'}`}
                onClick={() => setStatusFilter(tab.key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1.5 ${
                  active
                    ? 'bg-teal-600 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${
                    active ? 'bg-white/20 text-white' : 'bg-white text-slate-600'
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            );
          })}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setAppliedSearch(searchInput);
          }}
          className="flex items-center gap-2 w-full lg:w-auto"
        >
          <div className="relative flex-1 lg:w-64">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search active commitments..."
              aria-label="Search my active needs"
              data-testid="active-needs-search-input"
              className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
          >
            Search
          </button>
        </form>
      </div>

      {/* States */}
      {loading ? (
        <div
          role="status"
          aria-live="polite"
          data-testid="active-needs-loading"
          className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center text-center space-y-3"
        >
          <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
          <p className="text-sm font-semibold text-slate-800">
            Loading your active needs...
          </p>
        </div>
      ) : error ? (
        <div
          role="alert"
          data-testid="active-needs-error"
          className="bg-rose-50 rounded-2xl border border-rose-200 p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 text-rose-900"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-sm font-bold">Unable to load My Active Needs</h2>
              <p className="text-xs text-rose-800 mt-1">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={loadActiveNeeds}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-white border border-rose-300 hover:bg-rose-100 text-xs font-semibold text-rose-800 shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      ) : items.length === 0 && hasActiveFilters ? (
        <div
          data-testid="active-needs-filtered-empty"
          className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3"
        >
          <Search className="w-8 h-8 text-slate-400 mx-auto" />
          <h2 className="text-base font-bold text-slate-900">
            No commitments match this filter
          </h2>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Try switching status tabs or clearing your search query.
          </p>
          <button
            type="button"
            onClick={() => {
              setStatusFilter('');
              setSearchInput('');
              setAppliedSearch('');
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            Reset Filters
          </button>
        </div>
      ) : items.length === 0 ? (
        <div
          data-testid="active-needs-empty"
          className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3"
        >
          <ClipboardCheck className="w-9 h-9 text-slate-400 mx-auto" />
          <h2 className="text-base font-bold text-slate-900">
            No active need commitments yet
          </h2>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Your organization does not have any accepted or active community need commitments yet.
            Browse the Need Pool to request collaboration on eligible needs.
          </p>
          <Link
            href="/needs/pool"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            <HeartHandshake className="w-4 h-4" />
            <span>Browse Need Pool</span>
          </Link>
        </div>
      ) : (
        <div className="space-y-4" data-testid="active-needs-list">
          {items.map((item) => {
            const { need, collaboration, is_shared_need, can_update_collaboration, allowed_next_statuses } =
              item;
            const isBusy = mutatingId === collaboration.id;
            const canStart =
              can_update_collaboration && allowed_next_statuses.includes('in_progress');
            const canComplete =
              can_update_collaboration && allowed_next_statuses.includes('completed');
            const canEditProgress =
              can_update_collaboration &&
              (collaboration.status === 'accepted' || collaboration.status === 'in_progress');
            const pct =
              typeof collaboration.progress_percent === 'number'
                ? collaboration.progress_percent
                : null;

            return (
              <article
                key={collaboration.id}
                data-testid={`active-need-card-${collaboration.id}`}
                className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4"
              >
                {/* Header & Explicit Dual-Status Distinction */}
                <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${getUrgencyStyle(
                          need.urgency
                        )}`}
                      >
                        {formatUrgencyLabel(need.urgency)} Urgency
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700 border border-slate-200">
                        {formatCategoryLabel(need.category)}
                      </span>
                      {is_shared_need && (
                        <span
                          data-testid={`shared-need-badge-${collaboration.id}`}
                          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-50 text-indigo-800 border border-indigo-200"
                        >
                          <Users className="w-3 h-3" />
                          <span>
                            Shared Multi-NGO Need ({need.active_collaborators_count} NGOs)
                          </span>
                        </span>
                      )}
                    </div>

                    <h2 className="text-lg font-bold text-slate-900">
                      <Link
                        href={`/needs/${need.id}`}
                        className="hover:text-teal-700 transition-colors"
                      >
                        {need.title}
                      </Link>
                    </h2>

                    <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5 text-slate-400" />
                        {formatNeedLocation(need)}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="w-3.5 h-3.5 text-slate-400" />
                        {need.target_date
                          ? `Due ${formatNeedDate(need.target_date)}`
                          : need.timeframe_label || `Committed ${formatNeedDate(collaboration.committed_at)}`}
                      </span>
                      {collaboration.branch_name && (
                        <span className="inline-flex items-center gap-1">
                          <Building2 className="w-3.5 h-3.5 text-slate-400" />
                          Branch: {collaboration.branch_name}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Clearly Separated Overall Need Status vs This NGO's Contribution Status */}
                  <div className="grid grid-cols-2 gap-2 shrink-0 sm:min-w-[290px]">
                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                        Overall Need Status
                      </p>
                      <span
                        data-testid={`overall-need-status-${collaboration.id}`}
                        className={`mt-1 inline-flex px-2 py-0.5 rounded-full text-[11px] font-semibold border ${getNeedStatusStyle(
                          need.status
                        )}`}
                      >
                        {formatNeedStatusLabel(need.status)}
                      </span>
                    </div>
                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                        Your NGO Contribution
                      </p>
                      <span
                        data-testid={`ngo-contribution-status-${collaboration.id}`}
                        className={`mt-1 inline-flex px-2 py-0.5 rounded-full text-[11px] font-semibold border ${getCollaborationStatusStyle(
                          collaboration.status
                        )}`}
                      >
                        {formatCollaborationStatusLabel(collaboration.status)}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Commitment Details & Progress */}
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 bg-slate-50 rounded-xl p-4 border border-slate-100">
                  <div className="lg:col-span-7 space-y-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                      Your NGO Commitment
                    </p>
                    <p className="text-xs text-slate-800 leading-relaxed">
                      {collaboration.proposed_contribution}
                    </p>
                    {collaboration.progress_notes && (
                      <p className="text-xs text-slate-600 bg-white rounded-lg p-2.5 border border-slate-200">
                        <strong className="text-slate-700">Latest update:</strong>{' '}
                        {collaboration.progress_notes}
                      </p>
                    )}
                  </div>

                  <div className="lg:col-span-5 space-y-3">
                    {pct !== null && (
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-slate-700">
                            Contribution Progress
                          </span>
                          <span
                            data-testid={`contribution-progress-${collaboration.id}`}
                            className="font-bold text-teal-700"
                          >
                            {pct}%
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-slate-200 overflow-hidden">
                          <div
                            className="h-full bg-teal-600 rounded-full transition-all"
                            style={{ width: `${Math.min(100, Math.max(0, pct))}%` }}
                          />
                        </div>
                      </div>
                    )}

                    <div className="text-xs text-slate-600 space-y-1">
                      <p className="font-semibold text-slate-700">
                        Collaboration Context
                      </p>
                      {is_shared_need ? (
                        <p>
                          Shared across{' '}
                          <strong>{need.active_collaborators_count} NGOs</strong>:{' '}
                          {need.active_collaborators
                            .map((c) => c.organization_name)
                            .join(', ')}
                          . Updating your contribution does not overwrite partner NGOs’ work.
                        </p>
                      ) : (
                        <p>
                          Your NGO is currently participating on this community need. Additional
                          NGOs may still join through the Need Pool.
                        </p>
                      )}
                    </div>
                  </div>
                </div>

                {/* Real Backend-Supported Next Actions */}
                <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
                  <Link
                    href={`/needs/${need.id}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 hover:text-teal-700"
                  >
                    <span>View Need Details</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>

                  <div className="flex flex-wrap items-center gap-2">
                    {canStart && (
                      <button
                        type="button"
                        disabled={isBusy}
                        data-testid={`start-work-btn-${collaboration.id}`}
                        onClick={() => handleStatusTransition(item, 'in_progress')}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold disabled:opacity-50"
                      >
                        <Play className="w-3.5 h-3.5" />
                        <span>{isBusy ? 'Updating...' : 'Start Work'}</span>
                      </button>
                    )}

                    {canEditProgress && (
                      <button
                        type="button"
                        disabled={isBusy}
                        data-testid={`update-progress-btn-${collaboration.id}`}
                        onClick={() => openProgressModal(item)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold disabled:opacity-50"
                      >
                        <SlidersHorizontal className="w-3.5 h-3.5" />
                        <span>Update Progress</span>
                      </button>
                    )}

                    {canComplete && (
                      <button
                        type="button"
                        disabled={isBusy}
                        data-testid={`complete-contribution-btn-${collaboration.id}`}
                        onClick={() => handleStatusTransition(item, 'completed')}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>{isBusy ? 'Updating...' : 'Mark My Contribution Complete'}</span>
                      </button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Update Progress Modal */}
      {progressTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="progress-modal-title"
          data-testid="update-progress-modal"
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h2 id="progress-modal-title" className="text-base font-bold text-slate-900">
                  Update Contribution Progress
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 truncate max-w-xs">
                  {progressTarget.need.title}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setProgressTarget(null)}
                aria-label="Close modal"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSaveProgress} className="p-6 space-y-4">
              {progressModalError && (
                <div
                  role="alert"
                  className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800"
                >
                  {progressModalError}
                </div>
              )}

              <div>
                <label
                  htmlFor="progress-percent-input"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  Your NGO Contribution Progress: <strong>{progressPercent}%</strong>
                </label>
                <input
                  id="progress-percent-input"
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={progressPercent}
                  onChange={(e) => setProgressPercent(Number(e.target.value))}
                  className="w-full accent-teal-600"
                />
              </div>

              <div>
                <label
                  htmlFor="progress-notes-input"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  Progress Notes
                </label>
                <textarea
                  id="progress-notes-input"
                  rows={3}
                  value={progressNotes}
                  onChange={(e) => setProgressNotes(e.target.value)}
                  placeholder="Share non-sensitive delivery updates (avoid beneficiary personal details)..."
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setProgressTarget(null)}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingProgress}
                  data-testid="confirm-save-progress-btn"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
                >
                  {savingProgress ? 'Saving...' : 'Save Update'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
