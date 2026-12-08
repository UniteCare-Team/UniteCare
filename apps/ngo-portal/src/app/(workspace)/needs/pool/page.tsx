'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import {
  HeartHandshake,
  Search,
  MapPin,
  Calendar,
  Package,
  Users,
  RefreshCw,
  AlertCircle,
  Loader2,
  ClipboardCheck,
  ArrowRight,
  Plus,
  X,
  ShieldCheck,
  Filter,
  CheckCircle2,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type Branch,
  type NeedCategory,
  type NeedPoolItem,
  type NeedPoolListResponse,
  type NeedStatus,
  type NeedUrgency,
  type NeedsCapabilities,
} from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import { ReporterReviewPanel } from '@/components/needs/ReporterReviewPanel';
import {
  NEED_CATEGORY_OPTIONS,
  NEED_URGENCY_OPTIONS,
  POOL_STATUS_OPTIONS,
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

export default function NeedPoolPage() {
  const { organization, refreshDashboard } = useAuth();
  const { t } = useLanguage();

  const [items, setItems] = useState<NeedPoolItem[]>([]);
  const [total, setTotal] = useState(0);
  const [capabilities, setCapabilities] = useState<NeedsCapabilities | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Active tab: Verified Needs Pool vs Independent Reporter Submissions Review Queue
  const [activeTab, setActiveTab] = useState<'pool' | 'reporter_review'>('pool');
  const [reporterItems, setReporterItems] = useState<NeedPoolItem[]>([]);
  const [reporterPendingCount, setReporterPendingCount] = useState(0);
  const [reporterLoading, setReporterLoading] = useState(false);
  const [reporterError, setReporterError] = useState<string | null>(null);
  const [availableOnly, setAvailableOnly] = useState(false);
  const [acceptingPoolNeedId, setAcceptingPoolNeedId] = useState<string | null>(null);

  // Filters
  const [searchInput, setSearchInput] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('');
  const [urgencyFilter, setUrgencyFilter] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('');

  // Optional branch options for collaboration requests
  const [branches, setBranches] = useState<Branch[]>([]);

  // Request Collaboration modal state
  const [selectedNeed, setSelectedNeed] = useState<NeedPoolItem | null>(null);
  const [proposedContribution, setProposedContribution] = useState('');
  const [selectedBranchId, setSelectedBranchId] = useState('');
  const [submittingCollab, setSubmittingCollab] = useState(false);
  const [collabModalError, setCollabModalError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [withdrawingId, setWithdrawingId] = useState<string | null>(null);

  // Publish Need modal state
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [createTitle, setCreateTitle] = useState('');
  const [createDescription, setCreateDescription] = useState('');
  const [createCategory, setCreateCategory] = useState<NeedCategory>('disaster_relief');
  const [createUrgency, setCreateUrgency] = useState<NeedUrgency>('high');
  const [createLocality, setCreateLocality] = useState('');
  const [createCity, setCreateCity] = useState('');
  const [createState, setCreateState] = useState('');
  const [createTimeframe, setCreateTimeframe] = useState('');
  const [createTargetDate, setCreateTargetDate] = useState('');
  const [createResourceName, setCreateResourceName] = useState('');
  const [createResourceQty, setCreateResourceQty] = useState('');
  const [createResourceUnit, setCreateResourceUnit] = useState('');
  const [createDiscloseSource, setCreateDiscloseSource] = useState(true);
  const [submittingCreate, setSubmittingCreate] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const hasActiveFilters = Boolean(
    appliedSearch.trim() || categoryFilter || urgencyFilter || statusFilter || availableOnly
  );

  const loadReporterQueue = useCallback(async () => {
    if (typeof apiClient.needs.listReporterSubmissions !== 'function') {
      return;
    }
    setReporterLoading(true);
    setReporterError(null);
    try {
      const res = await apiClient.needs.listReporterSubmissions({ limit: 50 });
      setReporterItems(res.items || []);
      setReporterPendingCount(res.pending_verification_count ?? 0);
    } catch (err) {
      setReporterError(
        getSafeUserErrorMessage(
          err,
          'Unable to load Independent Reporter submissions right now.'
        )
      );
    } finally {
      setReporterLoading(false);
    }
  }, []);

  const loadPool = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response: NeedPoolListResponse = await apiClient.needs.listPool({
        search: appliedSearch.trim() || undefined,
        category: (categoryFilter || undefined) as NeedCategory | undefined,
        urgency: (urgencyFilter || undefined) as NeedUrgency | undefined,
        status: (statusFilter || undefined) as NeedStatus | undefined,
        available_only: availableOnly || undefined,
        limit: 50,
      });
      setItems(response.items || []);
      setTotal(response.total ?? response.items.length);
      setCapabilities(response.capabilities ?? null);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load the Need Pool right now. Please try again.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [appliedSearch, categoryFilter, urgencyFilter, statusFilter, availableOnly]);

  useEffect(() => {
    loadPool();
  }, [loadPool]);

  useEffect(() => {
    loadReporterQueue();
  }, [loadReporterQueue]);

  const handleRefreshAll = useCallback(async () => {
    await Promise.all([loadPool(), loadReporterQueue()]);
    if (refreshDashboard) {
      await refreshDashboard();
    }
  }, [loadPool, loadReporterQueue, refreshDashboard]);

  const handleAcceptPoolNeed = async (need: NeedPoolItem) => {
    setAcceptingPoolNeedId(need.id);
    setError(null);
    try {
      await apiClient.needs.accept(need.id, {
        notes: 'Accepted exclusive operational responsibility from Verified Needs Pool.',
      });
      setActionSuccess(
        `Accepted exclusive operational responsibility for "${need.title}". Manage delivery in My Active Needs.`
      );
      await handleRefreshAll();
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to accept responsibility. Another NGO may have already accepted this verified need.'
        )
      );
      await loadPool();
    } finally {
      setAcceptingPoolNeedId(null);
    }
  };

  useEffect(() => {
    if (!organization?.id || organization.capabilities?.can_view_branches === false) {
      return;
    }
    let cancelled = false;
    apiClient.organizations
      .getBranches(organization.id, { limit: 50 })
      .then((res) => {
        if (!cancelled) {
          setBranches(res.items || []);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setBranches([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [organization?.id, organization?.capabilities?.can_view_branches]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setAppliedSearch(searchInput);
  };

  const handleClearFilters = () => {
    setSearchInput('');
    setAppliedSearch('');
    setCategoryFilter('');
    setUrgencyFilter('');
    setStatusFilter('');
    setAvailableOnly(false);
  };

  const openCollaborationModal = (need: NeedPoolItem) => {
    setSelectedNeed(need);
    setProposedContribution('');
    setSelectedBranchId(branches.length === 1 ? branches[0].id : '');
    setCollabModalError(null);
  };

  const handleSubmitCollaboration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedNeed) return;
    if (proposedContribution.trim().length < 5) {
      setCollabModalError(
        'Please describe your NGO’s proposed contribution (at least 5 characters).'
      );
      return;
    }

    setSubmittingCollab(true);
    setCollabModalError(null);
    try {
      await apiClient.needs.requestCollaboration(selectedNeed.id, {
        proposed_contribution: proposedContribution.trim(),
        branch_id: selectedBranchId || null,
      });
      setSelectedNeed(null);
      setProposedContribution('');
      setActionSuccess(
        'Collaboration request submitted. Its status is now "Requested (Pending Approval)" and will appear in My Active Needs once approved.'
      );
      await loadPool();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setCollabModalError(
        getSafeUserErrorMessage(
          err,
          'Could not submit collaboration request. Please try again.'
        )
      );
    } finally {
      setSubmittingCollab(false);
    }
  };

  const handleWithdrawPending = async (need: NeedPoolItem) => {
    if (!need.my_collaboration) return;
    setWithdrawingId(need.id);
    setError(null);
    try {
      await apiClient.needs.updateCollaboration(need.id, need.my_collaboration.id, {
        status: 'withdrawn',
      });
      setActionSuccess(`Withdrew pending collaboration request for "${need.title}".`);
      await loadPool();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to withdraw collaboration request right now.'
        )
      );
    } finally {
      setWithdrawingId(null);
    }
  };

  const handleCreateNeed = async (e: React.FormEvent) => {
    e.preventDefault();
    if (createTitle.trim().length < 4) {
      setCreateError('Need title must be at least 4 characters.');
      return;
    }
    if (createDescription.trim().length < 10) {
      setCreateError('Please provide a concise description (at least 10 characters).');
      return;
    }
    if (createCity.trim().length < 2 || createState.trim().length < 2) {
      setCreateError('City and state/province are required.');
      return;
    }

    const resources = [];
    if (createResourceName.trim() || createResourceQty.trim() || createResourceUnit.trim()) {
      const qtyNum = Number(createResourceQty);
      if (!createResourceName.trim() || !createResourceUnit.trim() || !Number.isFinite(qtyNum) || qtyNum <= 0) {
        setCreateError(
          'If adding a resource requirement, provide a valid item name, quantity (> 0), and unit.'
        );
        return;
      }
      resources.push({
        name: createResourceName.trim(),
        quantity: qtyNum,
        unit: createResourceUnit.trim(),
      });
    }

    setSubmittingCreate(true);
    setCreateError(null);
    try {
      await apiClient.needs.create({
        title: createTitle.trim(),
        description: createDescription.trim(),
        category: createCategory,
        urgency: createUrgency,
        locality: createLocality.trim() || null,
        city: createCity.trim(),
        state_province: createState.trim(),
        required_resources: resources,
        disclose_source: createDiscloseSource,
        target_date: createTargetDate || null,
        timeframe_label: createTimeframe.trim() || null,
      });
      setCreateModalOpen(false);
      setCreateTitle('');
      setCreateDescription('');
      setCreateLocality('');
      setCreateCity('');
      setCreateState('');
      setCreateTimeframe('');
      setCreateTargetDate('');
      setCreateResourceName('');
      setCreateResourceQty('');
      setCreateResourceUnit('');
      setActionSuccess('Community need published to the Need Pool.');
      await loadPool();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setCreateError(
        getSafeUserErrorMessage(err, 'Unable to publish need. Please review the form.')
      );
    } finally {
      setSubmittingCreate(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="need-pool-page">
      {/* Header */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <HeartHandshake className="w-5 h-5 text-teal-600" />
            <h1 className="text-2xl font-bold text-slate-900">
              {t.nav_need_pool || 'Need Pool'}
            </h1>
            {!loading && !error && (
              <span
                data-testid="need-pool-total-badge"
                className="px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200 text-xs font-bold"
              >
                {total} eligible
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500">
            Browse verified community needs submitted through authorized UniteCare sources and
            request multi-NGO collaboration without exclusive ownership.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={loadPool}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
          <Link
            href="/needs/active"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm"
          >
            <ClipboardCheck className="w-3.5 h-3.5 text-teal-600" />
            <span>{t.nav_active_needs || 'My Active Needs'}</span>
          </Link>
          {capabilities?.can_create_need && (
            <button
              type="button"
              data-testid="open-create-need-btn"
              onClick={() => {
                setCreateError(null);
                setCreateModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Publish Need</span>
            </button>
          )}
        </div>
      </div>

      {/* Feedback Banner */}
      {actionSuccess && (
        <div
          role="status"
          data-testid="need-pool-success-banner"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center justify-between gap-3 text-xs text-emerald-900"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span className="font-medium">{actionSuccess}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionSuccess(null)}
            aria-label="Dismiss notification"
            className="text-emerald-700 hover:text-emerald-900"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Tab Switcher: Verified Needs Pool vs Independent Reporter Submissions Review Queue */}
      <div
        role="tablist"
        aria-label="Needs Pool views"
        className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'pool'}
          data-testid="tab-verified-needs-pool"
          onClick={() => setActiveTab('pool')}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-colors ${
            activeTab === 'pool'
              ? 'bg-teal-600 text-white shadow-xs'
              : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
          }`}
        >
          <ShieldCheck className="w-3.5 h-3.5" />
          <span>Verified Needs Pool</span>
          <span
            className={`px-1.5 py-0.5 rounded-full text-[10px] ${
              activeTab === 'pool' ? 'bg-teal-700 text-white' : 'bg-slate-100 text-slate-700'
            }`}
          >
            {total}
          </span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'reporter_review'}
          data-testid="tab-reporter-submissions"
          onClick={() => {
            setActiveTab('reporter_review');
            void loadReporterQueue();
          }}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-colors ${
            activeTab === 'reporter_review'
              ? 'bg-teal-600 text-white shadow-xs'
              : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
          }`}
        >
          <Users className="w-3.5 h-3.5" />
          <span>Independent Reporter Submissions</span>
          {reporterPendingCount > 0 && (
            <span
              data-testid="reporter-pending-count-badge"
              className="px-1.5 py-0.5 rounded-full text-[10px] bg-amber-100 text-amber-900 border border-amber-300"
            >
              {reporterPendingCount} pending
            </span>
          )}
        </button>
      </div>

      {activeTab === 'reporter_review' ? (
        <ReporterReviewPanel
          items={reporterItems}
          loading={reporterLoading}
          error={reporterError}
          onRefresh={handleRefreshAll}
          onActionSuccess={(msg) => setActionSuccess(msg)}
        />
      ) : (
        <>
      {/* Search and Filter Bar */}
      <form
        onSubmit={handleSearchSubmit}
        className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-3"
        aria-label="Filter Need Pool"
      >
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-12 gap-3">
          <div className="lg:col-span-5 relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search by need title, description, city, or locality..."
              aria-label="Search community needs"
              data-testid="need-pool-search-input"
              className="w-full pl-9 pr-3 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
            />
          </div>

          <div className="lg:col-span-2">
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label="Filter by category"
              data-testid="need-pool-category-filter"
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">All Categories</option>
              {NEED_CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <select
              value={urgencyFilter}
              onChange={(e) => setUrgencyFilter(e.target.value)}
              aria-label="Filter by urgency"
              data-testid="need-pool-urgency-filter"
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">All Urgencies</option>
              {NEED_URGENCY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter by need status"
              data-testid="need-pool-status-filter"
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">All Open Statuses</option>
              {POOL_STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-1 flex items-center gap-2">
            <button
              type="submit"
              data-testid="need-pool-search-submit"
              className="w-full px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors"
            >
              Apply
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between pt-1 text-xs gap-2">
          <label className="inline-flex items-center gap-2 text-slate-700 font-medium cursor-pointer">
            <input
              type="checkbox"
              checked={availableOnly}
              onChange={(e) => setAvailableOnly(e.target.checked)}
              data-testid="need-pool-available-only-checkbox"
              className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
            />
            <span>Show unclaimed / available needs only</span>
          </label>
          {hasActiveFilters && (
            <div className="flex items-center gap-3">
              <span className="text-slate-500 flex items-center gap-1.5">
                <Filter className="w-3.5 h-3.5" />
                Active filters applied
              </span>
              <button
                type="button"
                onClick={handleClearFilters}
                data-testid="need-pool-clear-filters"
                className="text-teal-700 hover:text-teal-800 font-semibold hover:underline"
              >
                Clear Filters
              </button>
            </div>
          )}
        </div>
      </form>

      {/* States: Loading / Error / Empty / Filtered Empty / Results */}
      {loading ? (
        <div
          role="status"
          aria-live="polite"
          data-testid="need-pool-loading"
          className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center text-center space-y-3"
        >
          <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
          <p className="text-sm font-semibold text-slate-800">Loading Need Pool...</p>
          <p className="text-xs text-slate-500">
            Retrieving eligible community needs and collaboration statuses.
          </p>
        </div>
      ) : error ? (
        <div
          role="alert"
          data-testid="need-pool-error"
          className="bg-rose-50 rounded-2xl border border-rose-200 p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 text-rose-900"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-sm font-bold">Unable to load Need Pool</h2>
              <p className="text-xs text-rose-800 mt-1">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={loadPool}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-white border border-rose-300 hover:bg-rose-100 text-xs font-semibold text-rose-800 shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      ) : items.length === 0 && hasActiveFilters ? (
        <div
          data-testid="need-pool-filtered-empty"
          className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3"
        >
          <Search className="w-8 h-8 text-slate-400 mx-auto" />
          <h2 className="text-base font-bold text-slate-900">
            No matching needs found
          </h2>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            No community needs in the Need Pool match your current search or filter criteria.
          </p>
          <button
            type="button"
            onClick={handleClearFilters}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            Clear Filters
          </button>
        </div>
      ) : items.length === 0 ? (
        <div
          data-testid="need-pool-empty"
          className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3"
        >
          <HeartHandshake className="w-9 h-9 text-slate-400 mx-auto" />
          <h2 className="text-base font-bold text-slate-900">
            No eligible needs in the Need Pool right now
          </h2>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Verified needs submitted by NGOs, volunteers, independent social workers, and field
            reporters will appear here automatically once available.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5" data-testid="need-pool-list">
          {items.map((need) => {
            const myCollab = need.my_collaboration;
            const locationText = formatNeedLocation(need);
            const isPendingRequest = myCollab?.status === 'requested';
            const isActiveCommitment =
              myCollab?.status === 'accepted' ||
              myCollab?.status === 'in_progress' ||
              myCollab?.status === 'completed';

            return (
              <article
                key={need.id}
                data-testid={`need-pool-card-${need.id}`}
                className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between gap-4 hover:border-slate-300 transition-colors"
              >
                <div className="space-y-3">
                  {/* Top Badges */}
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${getUrgencyStyle(
                        need.urgency
                      )}`}
                    >
                      {formatUrgencyLabel(need.urgency)} Urgency
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${getNeedStatusStyle(
                        need.status
                      )}`}
                    >
                      {formatNeedStatusLabel(need.status)}
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-700 border border-slate-200">
                      {formatCategoryLabel(need.category)}
                    </span>
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                      <ShieldCheck className="w-3 h-3" />
                      <span>Verified</span>
                    </span>
                    {need.occupancy_label && (
                      <span
                        data-testid={`need-occupancy-badge-${need.id}`}
                        className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                          need.is_occupied_by_other_ngo
                            ? 'bg-slate-100 text-slate-700 border-slate-300'
                            : need.claimed_by_my_organization
                              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                              : 'bg-teal-50 text-teal-800 border-teal-200'
                        }`}
                      >
                        {need.occupancy_label}
                      </span>
                    )}
                  </div>

                  {/* Title & Description */}
                  <div>
                    <h2 className="text-base font-bold text-slate-900">
                      <Link
                        href={`/needs/${need.id}`}
                        className="hover:text-teal-700 transition-colors"
                      >
                        {need.title}
                      </Link>
                    </h2>
                    <p className="text-xs text-slate-600 mt-1 line-clamp-3 leading-relaxed">
                      {need.description}
                    </p>
                  </div>

                  {/* Privacy-Safe Location, Timeframe, Source & Multi-NGO Collaboration */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs text-slate-600 bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <div className="flex items-start gap-1.5">
                      <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                      <span>{locationText}</span>
                    </div>
                    <div className="flex items-start gap-1.5">
                      <Calendar className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                      <span>
                        {need.target_date
                          ? `Target: ${formatNeedDate(need.target_date)}`
                          : need.timeframe_label || `Posted ${formatNeedDate(need.created_at)}`}
                        {need.target_date && need.timeframe_label
                          ? ` (${need.timeframe_label})`
                          : ''}
                      </span>
                    </div>
                    <div className="flex items-start gap-1.5">
                      <Users className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                      <span>
                        {need.active_collaborators_count === 0
                          ? 'Open for multi-NGO collaboration'
                          : `${need.active_collaborators_count} NGO${
                              need.active_collaborators_count === 1 ? '' : 's'
                            } collaborating`}
                      </span>
                    </div>
                    <div className="flex items-start gap-1.5">
                      <ShieldCheck className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                      <span data-testid={`need-source-${need.id}`}>
                        {need.source_disclosed && need.source_label
                          ? `Source: ${need.source_label}`
                          : 'Source undisclosed'}
                      </span>
                    </div>
                  </div>

                  {/* Required Resources */}
                  {need.required_resources && need.required_resources.length > 0 && (
                    <div className="space-y-1.5">
                      <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider flex items-center gap-1">
                        <Package className="w-3.5 h-3.5" />
                        <span>Required Resources</span>
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {need.required_resources.map((res, idx) => (
                          <span
                            key={`${need.id}-res-${idx}`}
                            className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-800 text-[11px] font-medium border border-slate-200"
                          >
                            {res.name}: <strong>{res.quantity}</strong> {res.unit}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Caller NGO's Actual Collaboration Request / Commitment Status */}
                  {myCollab && (
                    <div
                      data-testid={`my-collab-status-${need.id}`}
                      className={`p-2.5 rounded-xl border text-xs flex items-center justify-between gap-2 ${getCollaborationStatusStyle(
                        myCollab.status
                      )}`}
                    >
                      <span>
                        <strong>Your NGO Status:</strong>{' '}
                        {formatCollaborationStatusLabel(myCollab.status)}
                      </span>
                      {isPendingRequest && capabilities?.can_update_collaboration && (
                        <button
                          type="button"
                          onClick={() => handleWithdrawPending(need)}
                          disabled={withdrawingId === need.id}
                          data-testid={`withdraw-collab-btn-${need.id}`}
                          className="text-[11px] font-semibold underline hover:opacity-80 disabled:opacity-50"
                        >
                          {withdrawingId === need.id ? 'Withdrawing...' : 'Withdraw'}
                        </button>
                      )}
                    </div>
                  )}
                </div>

                {/* Footer Actions */}
                <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                  <Link
                    href={`/needs/${need.id}`}
                    data-testid={`view-need-detail-${need.id}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 hover:text-teal-700"
                  >
                    <span>View Details</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>

                  {need.is_occupied_by_other_ngo ? (
                    <span
                      data-testid={`occupied-other-ngo-${need.id}`}
                      className="px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 border border-slate-300 text-xs font-semibold"
                    >
                      {need.occupancy_label || 'Accepted by Another NGO'}
                    </span>
                  ) : isActiveCommitment || need.claimed_by_my_organization ? (
                    <Link
                      href="/needs/active"
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 text-xs font-semibold transition-colors"
                    >
                      <ClipboardCheck className="w-3.5 h-3.5" />
                      <span>Manage in My Active Needs</span>
                    </Link>
                  ) : need.can_accept_responsibility ? (
                    <button
                      type="button"
                      data-testid={`accept-pool-need-btn-${need.id}`}
                      disabled={acceptingPoolNeedId === need.id}
                      onClick={() => void handleAcceptPoolNeed(need)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors disabled:opacity-50"
                    >
                      <ClipboardCheck className="w-3.5 h-3.5" />
                      <span>
                        {acceptingPoolNeedId === need.id
                          ? 'Accepting...'
                          : 'Accept Responsibility'}
                      </span>
                    </button>
                  ) : need.can_request_collaboration ? (
                    <button
                      type="button"
                      data-testid={`request-collab-btn-${need.id}`}
                      onClick={() => openCollaborationModal(need)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
                    >
                      <HeartHandshake className="w-3.5 h-3.5" />
                      <span>Request Collaboration</span>
                    </button>
                  ) : isPendingRequest ? (
                    <span
                      data-testid={`pending-collab-indicator-${need.id}`}
                      className="px-3 py-1.5 rounded-lg bg-amber-50 text-amber-800 border border-amber-200 text-xs font-semibold"
                    >
                      Request Pending
                    </span>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      )}
        </>
      )}

      {/* Request Collaboration Modal */}
      {selectedNeed && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="collab-modal-title"
          data-testid="request-collaboration-modal"
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-lg overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h2 id="collab-modal-title" className="text-base font-bold text-slate-900">
                  Request Collaboration
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 truncate max-w-sm">
                  {selectedNeed.title}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNeed(null)}
                aria-label="Close modal"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSubmitCollaboration} className="p-6 space-y-4">
              <div className="p-3 rounded-xl bg-sky-50 border border-sky-200 text-xs text-sky-900">
                Multiple NGOs may collaborate on this need. Submitting this request records a{' '}
                <strong>pending collaboration request</strong> and does not claim exclusive
                ownership or auto-commit your organization until approved.
              </div>

              {collabModalError && (
                <div
                  role="alert"
                  className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800"
                >
                  {collabModalError}
                </div>
              )}

              <div>
                <label
                  htmlFor="proposed-contribution"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  Proposed Contribution *
                </label>
                <textarea
                  id="proposed-contribution"
                  rows={4}
                  required
                  value={proposedContribution}
                  onChange={(e) => setProposedContribution(e.target.value)}
                  placeholder="Describe the supplies, capacity, or support your NGO can contribute..."
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              {branches.length > 0 && (
                <div>
                  <label
                    htmlFor="collab-branch-select"
                    className="block text-xs font-semibold text-slate-700 mb-1"
                  >
                    Coordinating Branch (Optional)
                  </label>
                  <select
                    id="collab-branch-select"
                    value={selectedBranchId}
                    onChange={(e) => setSelectedBranchId(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="">Organization-wide coordination</option>
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name} ({b.branch_code})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedNeed(null)}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingCollab}
                  data-testid="confirm-request-collab-btn"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
                >
                  {submittingCollab ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      <span>Submitting...</span>
                    </>
                  ) : (
                    <span>Submit Collaboration Request</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Publish Community Need Modal */}
      {createModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-need-modal-title"
          data-testid="create-need-modal"
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-xl max-h-[90vh] overflow-y-auto">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between sticky top-0 bg-white">
              <h2 id="create-need-modal-title" className="text-base font-bold text-slate-900">
                Publish Community Need to Pool
              </h2>
              <button
                type="button"
                onClick={() => setCreateModalOpen(false)}
                aria-label="Close modal"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleCreateNeed} className="p-6 space-y-4">
              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
                <strong>Privacy notice:</strong> Enter only locality/ward, city, and state. Never
                include beneficiary names, personal phone numbers, or exact house addresses.
              </div>

              {createError && (
                <div
                  role="alert"
                  className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800"
                >
                  {createError}
                </div>
              )}

              <div>
                <label htmlFor="need-title" className="block text-xs font-semibold text-slate-700 mb-1">
                  Need Title *
                </label>
                <input
                  id="need-title"
                  type="text"
                  required
                  value={createTitle}
                  onChange={(e) => setCreateTitle(e.target.value)}
                  placeholder="e.g. Clean drinking water supply for Ward 12 flood shelter"
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                />
              </div>

              <div>
                <label htmlFor="need-desc" className="block text-xs font-semibold text-slate-700 mb-1">
                  Description *
                </label>
                <textarea
                  id="need-desc"
                  rows={3}
                  required
                  value={createDescription}
                  onChange={(e) => setCreateDescription(e.target.value)}
                  placeholder="Describe the community need, estimated scale, and coordination notes..."
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="need-category" className="block text-xs font-semibold text-slate-700 mb-1">
                    Category
                  </label>
                  <select
                    id="need-category"
                    value={createCategory}
                    onChange={(e) => setCreateCategory(e.target.value as NeedCategory)}
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white"
                  >
                    {NEED_CATEGORY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="need-urgency" className="block text-xs font-semibold text-slate-700 mb-1">
                    Urgency
                  </label>
                  <select
                    id="need-urgency"
                    value={createUrgency}
                    onChange={(e) => setCreateUrgency(e.target.value as NeedUrgency)}
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white"
                  >
                    {NEED_URGENCY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label htmlFor="need-locality" className="block text-xs font-semibold text-slate-700 mb-1">
                    Locality / Ward
                  </label>
                  <input
                    id="need-locality"
                    type="text"
                    value={createLocality}
                    onChange={(e) => setCreateLocality(e.target.value)}
                    placeholder="e.g. Ward 12"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label htmlFor="need-city" className="block text-xs font-semibold text-slate-700 mb-1">
                    City *
                  </label>
                  <input
                    id="need-city"
                    type="text"
                    required
                    value={createCity}
                    onChange={(e) => setCreateCity(e.target.value)}
                    placeholder="e.g. Kolkata"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label htmlFor="need-state" className="block text-xs font-semibold text-slate-700 mb-1">
                    State / Province *
                  </label>
                  <input
                    id="need-state"
                    type="text"
                    required
                    value={createState}
                    onChange={(e) => setCreateState(e.target.value)}
                    placeholder="e.g. West Bengal"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label htmlFor="need-res-name" className="block text-xs font-semibold text-slate-700 mb-1">
                    Resource Item (Optional)
                  </label>
                  <input
                    id="need-res-name"
                    type="text"
                    value={createResourceName}
                    onChange={(e) => setCreateResourceName(e.target.value)}
                    placeholder="e.g. Water Pouches"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label htmlFor="need-res-qty" className="block text-xs font-semibold text-slate-700 mb-1">
                    Quantity
                  </label>
                  <input
                    id="need-res-qty"
                    type="number"
                    min="1"
                    step="any"
                    value={createResourceQty}
                    onChange={(e) => setCreateResourceQty(e.target.value)}
                    placeholder="e.g. 500"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label htmlFor="need-res-unit" className="block text-xs font-semibold text-slate-700 mb-1">
                    Unit
                  </label>
                  <input
                    id="need-res-unit"
                    type="text"
                    value={createResourceUnit}
                    onChange={(e) => setCreateResourceUnit(e.target.value)}
                    placeholder="e.g. packs"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="need-target-date" className="block text-xs font-semibold text-slate-700 mb-1">
                    Target Date (Optional)
                  </label>
                  <input
                    id="need-target-date"
                    type="date"
                    value={createTargetDate}
                    onChange={(e) => setCreateTargetDate(e.target.value)}
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label htmlFor="need-timeframe" className="block text-xs font-semibold text-slate-700 mb-1">
                    Timeframe Note (Optional)
                  </label>
                  <input
                    id="need-timeframe"
                    type="text"
                    value={createTimeframe}
                    onChange={(e) => setCreateTimeframe(e.target.value)}
                    placeholder="e.g. Within 48 hours"
                    className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300"
                  />
                </div>
              </div>

              <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={createDiscloseSource}
                  onChange={(e) => setCreateDiscloseSource(e.target.checked)}
                  className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                />
                <span>Disclose submitting organization name to partner NGOs in the Need Pool</span>
              </label>

              <div className="pt-2 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateModalOpen(false)}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submittingCreate}
                  data-testid="confirm-create-need-btn"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
                >
                  {submittingCreate ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      <span>Publishing...</span>
                    </>
                  ) : (
                    <span>Publish to Need Pool</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
