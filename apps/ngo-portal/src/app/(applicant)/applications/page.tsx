'use client';

import React, { useState, useEffect, useMemo } from 'react';
import Link from 'next/link';
import {
  FileText,
  Clock,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Archive,
  Search,
  Filter,
  PlusCircle,
  ExternalLink,
  RefreshCw,
  Building2,
  MapPin,
  Calendar,
  Layers,
  ArrowRight,
  ShieldAlert,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import {
  UniteCareApiClient,
  OnboardingApplicationSummary as ApplicationSummary,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';

export default function ApplicationsListPage() {
  const { t } = useLanguage();

  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Filters & Search
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedStatus, setSelectedStatus] = useState<string>('all');

  const fetchApplications = async (isManualRefresh = false) => {
    if (isManualRefresh) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const client = new UniteCareApiClient();
      const list = await client.listMyApplications();
      setApplications(list || []);
    } catch (err: any) {
      if (err?.status === 401 && !err?.isUpstreamChallenge) {
        setError(t.unauthorized || 'Please sign in to view your applications.');
      } else {
        setError(getSafeUserErrorMessage(err, t.error_state || 'Unable to load applications.'));
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchApplications();
  }, []);

  // Filtered applications
  const filteredApplications = useMemo(() => {
    return applications.filter((app) => {
      const matchesStatus =
        selectedStatus === 'all' ? true : app.status === selectedStatus;
      const q = searchQuery.toLowerCase().trim();
      const matchesQuery =
        !q ||
        app.legal_name.toLowerCase().includes(q) ||
        (app.display_name && app.display_name.toLowerCase().includes(q)) ||
        app.registration_number.toLowerCase().includes(q) ||
        app.id.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [applications, selectedStatus, searchQuery]);

  // Counts for top metric counters
  const counts = useMemo(() => {
    return {
      total: applications.length,
      underReview: applications.filter(
        (a) => a.status === 'submitted' || a.status === 'under_review'
      ).length,
      corrections: applications.filter((a) => a.status === 'correction_requested')
        .length,
      approved: applications.filter((a) => a.status === 'approved').length,
    };
  }, [applications]);

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'draft':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
            <Clock className="w-3.5 h-3.5 text-slate-500" />
            <span>Draft</span>
          </span>
        );
      case 'submitted':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-sky-50 text-sky-800 border border-sky-200">
            <Clock className="w-3.5 h-3.5 text-sky-600" />
            <span>Submitted (Awaiting Review)</span>
          </span>
        );
      case 'under_review':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
            <Clock className="w-3.5 h-3.5 text-amber-600 animate-pulse" />
            <span>Under Verification Review</span>
          </span>
        );
      case 'correction_requested':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-800 border border-rose-200 animate-pulse">
            <AlertCircle className="w-3.5 h-3.5 text-rose-600" />
            <span>Action Required: Correction Requested</span>
          </span>
        );
      case 'approved':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            <span>Approved & Verified</span>
          </span>
        );
      case 'rejected':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-800 border border-rose-200">
            <XCircle className="w-3.5 h-3.5 text-rose-600" />
            <span>Rejected</span>
          </span>
        );
      case 'withdrawn':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
            <Archive className="w-3.5 h-3.5 text-slate-500" />
            <span>Withdrawn</span>
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
            <span>{status}</span>
          </span>
        );
    }
  };

  const getActionButton = (app: ApplicationSummary) => {
    switch (app.status) {
      case 'correction_requested':
        return (
          <Link
            href={`/applications/${app.id}`}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm transition-colors"
          >
            <ShieldAlert className="w-4 h-4" />
            <span>Amends Required →</span>
          </Link>
        );
      case 'draft':
        return (
          <Link
            href={`/register?application_id=${app.id}`}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <span>Continue Draft →</span>
          </Link>
        );
      case 'approved':
        return (
          <Link
            href={`/applications/${app.id}`}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <span>View Status / Workspace →</span>
          </Link>
        );
      case 'rejected':
        return (
          <Link
            href={`/applications/${app.id}`}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition-colors"
          >
            <span>View Determination →</span>
          </Link>
        );
      default:
        return (
          <Link
            href={`/applications/${app.id}`}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold transition-colors"
          >
            <span>Track Review →</span>
          </Link>
        );
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-slate-200">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
            <span>UniteCare Portal</span>
            <span>/</span>
            <span className="text-teal-700 font-semibold">Application Tracking</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            NGO Applications & Status Tracking
          </h1>
          <p className="text-sm text-slate-600 mt-1 max-w-2xl">
            Track onboarding applications, view verification review status, amend requested
            corrections, and monitor statutory approvals.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => fetchApplications(true)}
            disabled={refreshing || loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-sm disabled:opacity-50"
            title="Refresh application status"
          >
            <RefreshCw
              className={`w-4 h-4 text-slate-500 ${refreshing ? 'animate-spin' : ''}`}
            />
            <span className="hidden sm:inline">Refresh</span>
          </button>
          <Link
            href="/register"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors"
          >
            <PlusCircle className="w-4 h-4" />
            <span>New NGO Application</span>
          </Link>
        </div>
      </div>

      {/* Metrics Banner */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 my-6">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-semibold text-slate-500">Total Applications</div>
          <div className="text-2xl font-black text-slate-900 mt-1">{counts.total}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-semibold text-sky-600">In Verification Review</div>
          <div className="text-2xl font-black text-sky-900 mt-1">
            {counts.underReview}
          </div>
        </div>
        <div
          className={`bg-white border rounded-xl p-4 shadow-sm ${
            counts.corrections > 0
              ? 'border-rose-300 bg-rose-50/30'
              : 'border-slate-200'
          }`}
        >
          <div className="text-xs font-semibold text-rose-700">Action Required</div>
          <div className="text-2xl font-black text-rose-800 mt-1">
            {counts.corrections}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-semibold text-emerald-700">Approved & Verified</div>
          <div className="text-2xl font-black text-emerald-900 mt-1">
            {counts.approved}
          </div>
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-sm mb-6 flex flex-col sm:flex-row items-center gap-3">
        <div className="relative flex-1 w-full">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by legal name, moniker, registration # or ID..."
            className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <Filter className="w-4 h-4 text-slate-400 shrink-0" />
          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="w-full sm:w-48 text-xs border border-slate-200 rounded-lg px-2.5 py-2 focus:outline-none focus:ring-2 focus:ring-teal-500 bg-white"
          >
            <option value="all">All Statuses ({applications.length})</option>
            <option value="draft">Draft</option>
            <option value="submitted">Submitted</option>
            <option value="under_review">Under Review</option>
            <option value="correction_requested">Correction Requested</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="withdrawn">Withdrawn</option>
          </select>
        </div>
      </div>

      {/* Error Alert */}
      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-start gap-2.5 mb-6">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <div className="flex-1">
            <span className="font-semibold block">Error Loading Applications</span>
            {error}
          </div>
          <button
            type="button"
            onClick={() => fetchApplications()}
            className="text-xs font-bold text-rose-800 hover:underline shrink-0"
          >
            Try Again
          </button>
        </div>
      )}

      {/* Loading Skeleton */}
      {loading && (
        <div className="space-y-4">
          {[1, 2].map((i) => (
            <div
              key={i}
              className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm animate-pulse space-y-3"
            >
              <div className="h-5 bg-slate-200 rounded w-1/3"></div>
              <div className="h-4 bg-slate-100 rounded w-1/2"></div>
              <div className="h-4 bg-slate-100 rounded w-1/4"></div>
            </div>
          ))}
        </div>
      )}

      {/* Empty State */}
      {!loading && !error && filteredApplications.length === 0 && (
        <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center shadow-sm max-w-lg mx-auto my-8">
          <div className="w-14 h-14 bg-teal-50 border border-teal-200 rounded-2xl flex items-center justify-center text-teal-700 mx-auto mb-4">
            <FileText className="w-7 h-7" />
          </div>
          <h2 className="text-lg font-bold text-slate-900">
            {applications.length === 0
              ? 'No Applications Found'
              : 'No Applications Match Filters'}
          </h2>
          <p className="text-xs text-slate-500 mt-1 mb-6 max-w-sm mx-auto">
            {applications.length === 0
              ? 'You have not submitted or initiated any NGO onboarding applications yet. Start a new registration to join the UniteCare network.'
              : 'Try clearing your search query or changing the status filter to see other applications.'}
          </p>
          {applications.length === 0 ? (
            <Link
              href="/register"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors"
            >
              <PlusCircle className="w-4 h-4" />
              <span>Start NGO Registration</span>
            </Link>
          ) : (
            <button
              type="button"
              onClick={() => {
                setSearchQuery('');
                setSelectedStatus('all');
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Reset Filters
            </button>
          )}
        </div>
      )}

      {/* Applications List */}
      {!loading && filteredApplications.length > 0 && (
        <div className="space-y-4">
          {filteredApplications.map((app) => (
            <div
              key={app.id}
              className={`bg-white border rounded-xl p-5 shadow-sm transition-all hover:shadow-md ${
                app.status === 'correction_requested'
                  ? 'border-rose-300 hover:border-rose-400 ring-1 ring-rose-200'
                  : 'border-slate-200 hover:border-slate-300'
              }`}
            >
              <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
                <div className="space-y-2 flex-1">
                  {/* Title & Badges */}
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base sm:text-lg font-bold text-slate-900 hover:text-teal-700 transition-colors">
                      <Link href={`/applications/${app.id}`}>{app.legal_name}</Link>
                    </h2>
                    {getStatusBadge(app.status)}
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-700 border border-slate-200">
                      <Layers className="w-3 h-3 text-slate-500" />
                      <span>Rev #{app.current_revision_number}</span>
                    </span>
                  </div>

                  {/* Moniker & Category */}
                  <div className="text-xs text-slate-600 flex flex-wrap items-center gap-x-4 gap-y-1">
                    {app.display_name && app.display_name !== app.legal_name && (
                      <span className="font-medium text-slate-700">
                        Operating Moniker: <strong>{app.display_name}</strong>
                      </span>
                    )}
                    <span className="capitalize">
                      Category: <strong>{app.ngo_category}</strong>
                    </span>
                    <span>
                      Reg #: <code>{app.registration_number}</code>
                    </span>
                    <span className="text-slate-400">|</span>
                    <span className="font-mono text-[11px] text-slate-400" title="Application ID">
                      ID: {app.id.slice(0, 8)}...
                    </span>
                  </div>

                  {/* Location & Timestamps */}
                  <div className="text-xs text-slate-500 flex flex-wrap items-center gap-x-4 gap-y-1 pt-1">
                    <div className="flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5 text-slate-400" />
                      <span>
                        {app.city}, {app.state}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      <Calendar className="w-3.5 h-3.5 text-slate-400" />
                      <span>
                        Submitted:{' '}
                        {app.submitted_at
                          ? new Date(app.submitted_at).toLocaleDateString()
                          : 'Draft (Not submitted)'}
                      </span>
                    </div>
                    <div>
                      <span>
                        Updated: {new Date(app.updated_at).toLocaleDateString()}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Actions */}
                <div className="flex items-center gap-2 pt-2 lg:pt-0 border-t lg:border-t-0 border-slate-100 shrink-0">
                  {getActionButton(app)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
