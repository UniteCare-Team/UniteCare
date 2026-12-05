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
  RefreshCw,
  Building2,
  MapPin,
  Calendar,
  Layers,
  ShieldAlert,
  Users,
  Lock,
  Bell,
  Download,
  ArrowRight,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { resolveAuthorizedWorkspaceHome } from '@/lib/route-policy';
import {
  UniteCareApiClient,
  OnboardingApplicationSummary as ApplicationSummary,
  MembershipRequestDTO,
  NgoDashboardResponse,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';

function formatTimestamp(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function ApplicationsListPage() {
  const { t } = useLanguage();

  const [dashboard, setDashboard] = useState<NgoDashboardResponse | null>(null);
  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [membershipRequests, setMembershipRequests] = useState<MembershipRequestDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Pending NGO Individual Dashboard Tabs
  const [dashboardTab, setDashboardTab] = useState<
    'overview' | 'timeline' | 'documents' | 'notifications'
  >('overview');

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
      const client = new UniteCareApiClient({
        baseUrl: typeof window !== 'undefined' ? '' : undefined,
      });
      const [list, memRes, dashRes] = await Promise.all([
        client.listMyApplications(),
        client.listMyMembershipRequests().catch(() => ({ items: [], total: 0 })),
        typeof client.getMyNgoDashboard === 'function'
          ? client.getMyNgoDashboard().catch(() => null)
          : Promise.resolve(null),
      ]);
      setApplications(list || []);
      setMembershipRequests(memRes?.items || []);
      setDashboard(dashRes);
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
      total: applications.length + membershipRequests.length,
      underReview:
        applications.filter(
          (a) => a.status === 'submitted' || a.status === 'under_review'
        ).length + membershipRequests.filter((m) => m.status === 'pending').length,
      corrections: applications.filter((a) => a.status === 'correction_requested')
        .length,
      approved:
        applications.filter((a) => a.status === 'approved').length +
        membershipRequests.filter((m) => m.status === 'approved').length,
    };
  }, [applications, membershipRequests]);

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
      case 'pending':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-sky-50 text-sky-800 border border-sky-200">
            <Clock className="w-3.5 h-3.5 text-sky-600" />
            <span>{status === 'pending' ? 'Pending NGO Admin Approval' : 'Submitted (Awaiting Review)'}</span>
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
            <span>
              {t.status_correction_requested === 'Correction Requested'
                ? 'Action Required: Correction Requested'
                : t.status_correction_requested}
            </span>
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

  const getDisplayStatusPill = (displayStatus: string) => {
    switch (displayStatus) {
      case 'Approved':
        return 'bg-emerald-100 text-emerald-800 border-emerald-200';
      case 'Action Required':
      case 'Rejected':
      case 'Suspended':
        return 'bg-rose-100 text-rose-800 border-rose-200';
      case 'Under Review':
        return 'bg-amber-100 text-amber-800 border-amber-200';
      case 'Submitted':
      case 'Resubmitted':
        return 'bg-sky-100 text-sky-800 border-sky-200';
      default:
        return 'bg-slate-100 text-slate-700 border-slate-200';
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

  const primaryOrgName =
    dashboard?.organization?.display_name ||
    dashboard?.organization?.name ||
    dashboard?.application?.legal_name ||
    null;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-slate-200">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
            <span>UniteCare Portal</span>
            <span>/</span>
            <span className="text-teal-700 font-semibold">Application & Membership Tracking</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            {t.apps_page_title || 'NGO Applications & Status Tracking'}
          </h1>
          <p className="text-sm text-slate-600 mt-1 max-w-2xl">
            {t.apps_page_subtitle ||
              'Track NGO onboarding registrations, monitor membership requests to join existing NGOs, amend requested corrections, and view verification status.'}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => fetchApplications(true)}
            disabled={refreshing || loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-sm disabled:opacity-50"
            title={t.refresh || 'Refresh application status'}
          >
            <RefreshCw
              className={`w-4 h-4 text-slate-500 ${refreshing ? 'animate-spin' : ''}`}
            />
            <span className="hidden sm:inline">{t.refresh || 'Refresh'}</span>
          </button>
          <Link
            href="/register"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors"
          >
            <PlusCircle className="w-4 h-4" />
            <span>{t.apps_join_or_register || 'Join or Register an NGO'}</span>
          </Link>
        </div>
      </div>

      {/* Individual Organization-Scoped NGO Dashboard (Pending / Active Status Hub) */}
      {!loading && dashboard && (dashboard.organization || dashboard.application) && (
        <section
          data-testid="individual-ngo-dashboard"
          className="my-6 bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden"
        >
          {/* Identity & Status Banner */}
          <div className="bg-slate-900 text-white p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  data-testid="ngo-dashboard-display-status"
                  className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold border ${getDisplayStatusPill(
                    dashboard.display_status
                  )}`}
                >
                  {dashboard.display_status}
                </span>
                {dashboard.organization?.official_reference && (
                  <span className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 font-mono text-[11px] text-teal-300">
                    {dashboard.organization.official_reference}
                  </span>
                )}
                {dashboard.application?.registration_number && (
                  <span className="text-[11px] text-slate-300">
                    Reg # {dashboard.application.registration_number}
                  </span>
                )}
              </div>
              <h2 className="text-xl font-bold text-white">{primaryOrgName}</h2>
              <p className="text-xs text-slate-300 max-w-2xl leading-relaxed">
                {dashboard.status_explanation}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {dashboard.dashboard_mode === 'verified_operational' ? (() => {
                const resolvedRoles = dashboard.user?.roles ?? [];
                const targetHome = resolveAuthorizedWorkspaceHome(resolvedRoles);
                if (targetHome === '/applications') {
                  return (
                    <span
                      data-testid="active-volunteer-membership-badge"
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-500/20 border border-emerald-400/40 text-emerald-100 text-xs font-bold"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-300" />
                      <span>Active NGO Volunteer Membership</span>
                    </span>
                  );
                }
                return (
                  <Link
                    href={targetHome}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-bold shadow-sm transition-colors"
                  >
                    <span>
                      {targetHome === '/officer/overview'
                        ? 'Open Needs Officer Workspace'
                        : t.apps_open_verified_dashboard || 'Open Verified NGO Dashboard'}
                    </span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                );
              })() : dashboard.application ? (
                <Link
                  href={
                    dashboard.application.status === 'draft'
                      ? `/register?application_id=${dashboard.application.id}`
                      : `/applications/${dashboard.application.id}`
                  }
                  className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold shadow-sm transition-colors ${
                    dashboard.application.status === 'correction_requested'
                      ? 'bg-rose-600 hover:bg-rose-500 text-white'
                      : 'bg-teal-600 hover:bg-teal-500 text-white'
                  }`}
                >
                  <span>
                    {dashboard.application.status === 'correction_requested'
                      ? t.apps_resolve_corrections || 'Resolve Requested Corrections'
                      : dashboard.application.status === 'draft'
                        ? t.apps_continue_draft || 'Continue Application Draft'
                        : t.apps_inspect_application || 'Inspect Full Application'}
                  </span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              ) : null}
            </div>
          </div>

          {/* Dashboard Sub-Navigation Tabs */}
          <div className="flex items-center gap-1 px-4 sm:px-6 border-b border-slate-200 bg-slate-50/70 overflow-x-auto">
            {(
              [
                { id: 'overview', label: t.apps_tab_overview || 'Application Status & Progress' },
                { id: 'timeline', label: `${t.apps_tab_timeline || 'Timeline'} (${dashboard.timeline.length})` },
                {
                  id: 'documents',
                  label: `${t.apps_tab_documents || 'Profile & Documents'} (${dashboard.application?.documents?.length ?? 0})`,
                },
                {
                  id: 'notifications',
                  label: `${t.apps_tab_notifications || 'Notifications & Modules'} (${dashboard.notifications.length})`,
                },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setDashboardTab(tab.id)}
                className={`px-3.5 py-3 text-xs font-bold border-b-2 transition-colors whitespace-nowrap ${
                  dashboardTab === tab.id
                    ? 'border-teal-600 text-teal-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="p-5 sm:p-6">
            {/* TAB 1: Overview & Real Progress */}
            {dashboardTab === 'overview' && (
              <div className="space-y-5">
                {/* Prominent Correction Request Summary when Corrections are Required */}
                {dashboard.application?.status === 'correction_requested' && (
                  <div
                    data-testid="dashboard-correction-summary"
                    className="p-4 sm:p-5 rounded-xl bg-rose-50 border border-rose-300 space-y-3 text-xs text-rose-950"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                      <div className="flex items-start gap-2.5">
                        <ShieldAlert className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
                        <div>
                          <h3 className="text-sm font-extrabold text-rose-950">
                            {t.apps_correction_summary_title || 'Corrections Requested by Platform Admin'}
                          </h3>
                          <p className="text-xs text-rose-800 mt-0.5">
                            {t.apps_correction_next_step ||
                              'Next step: Open your application, update the highlighted fields or documents below, and resubmit for review.'}
                          </p>
                        </div>
                      </div>
                      <Link
                        href={`/applications/${dashboard.application.id}`}
                        className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm transition-colors shrink-0"
                      >
                        <span>{t.apps_resolve_corrections || 'Resolve Requested Corrections'}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </div>

                    {(dashboard.application.correction_requests || [])
                      .filter((c) => c.status === 'pending')
                      .map((corr) => (
                        <div
                          key={corr.id}
                          className="bg-white border border-rose-200 rounded-lg p-3.5 space-y-2"
                        >
                          <div className="flex items-center justify-between text-[11px] text-rose-700 font-semibold">
                            <span>{t.reviewer_comments || 'Reviewer Comments'}:</span>
                            <span>{new Date(corr.created_at).toLocaleString()}</span>
                          </div>
                          <p className="text-xs text-slate-800 italic">&ldquo;{corr.general_comments}&rdquo;</p>
                          {corr.requested_changes.length > 0 && (
                            <div className="pt-1 space-y-1">
                              <span className="font-bold text-[11px] text-rose-900 block">
                                {t.requested_changes || 'Requested Changes'} ({corr.requested_changes.length}):
                              </span>
                              <ul className="space-y-1">
                                {corr.requested_changes.map((item, idx) => (
                                  <li
                                    key={idx}
                                    className="flex items-start gap-1.5 text-xs bg-rose-50/70 px-2.5 py-1.5 rounded border border-rose-100"
                                  >
                                    <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0 mt-0.5" />
                                    <span>
                                      <strong className="font-mono text-[11px] text-slate-900">
                                        {item.field_or_doc}:
                                      </strong>{' '}
                                      {item.instructions}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      ))}
                  </div>
                )}

                {dashboard.progress && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-slate-800">{t.apps_profile_completion || 'Profile Completion'}</span>
                        <span
                          data-testid="progress-profile-pct"
                          className="font-extrabold text-teal-700"
                        >
                          {dashboard.progress.profile_completion_percent}% ({dashboard.progress.profile_completed_fields} of{' '}
                          {dashboard.progress.profile_total_fields})
                        </span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                        <div
                          className="h-full bg-teal-600 rounded-full transition-all"
                          style={{ width: `${dashboard.progress.profile_completion_percent}%` }}
                        />
                      </div>
                    </div>

                    <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-slate-800">Required Compliance Documents</span>
                        <span
                          data-testid="progress-docs-count"
                          className="font-extrabold text-teal-700"
                        >
                          {dashboard.progress.required_documents_uploaded} of{' '}
                          {dashboard.progress.required_documents_total} required documents uploaded
                        </span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                        <div
                          className="h-full bg-emerald-600 rounded-full transition-all"
                          style={{
                            width: `${Math.min(
                              100,
                              Math.round(
                                (dashboard.progress.required_documents_uploaded /
                                  Math.max(1, dashboard.progress.required_documents_total)) *
                                  100
                              )
                            )}%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>
                )}

                {dashboard.progress && dashboard.progress.sections.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
                    {dashboard.progress.sections.map((sec) => (
                      <div
                        key={sec.key}
                        className={`p-3 rounded-xl border text-xs ${
                          sec.status === 'complete'
                            ? 'border-emerald-200 bg-emerald-50/40'
                            : sec.status === 'action_required'
                              ? 'border-rose-300 bg-rose-50/50'
                              : 'border-slate-200 bg-white'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1 mb-1">
                          <span className="font-bold text-slate-900">{sec.label}</span>
                          {sec.status === 'complete' ? (
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                          ) : sec.status === 'action_required' ? (
                            <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                          ) : (
                            <Clock className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                          )}
                        </div>
                        <p className="text-[11px] text-slate-600 leading-snug">{sec.detail}</p>
                      </div>
                    ))}
                  </div>
                )}

                {/* Pending Operational Restriction Notice */}
                {!dashboard.operational_summary.is_operational_active && (
                  <div
                    data-testid="pending-operational-lock-notice"
                    className="p-4 rounded-xl bg-amber-50 border border-amber-200 flex items-start gap-3 text-xs text-amber-950"
                  >
                    <Lock className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-bold">Operational Workspace Locked Pending Platform Admin Verification</p>
                      <p className="mt-0.5 text-amber-900">
                        You can manage your NGO profile draft, compliance documents, and correction requests here. Operational modules (Branches, Membership Approvals, Governance & Verified Achievements) unlock automatically once Platform Admin approves and activates your organization.
                      </p>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* TAB 2: Chronological Progress Timeline */}
            {dashboardTab === 'timeline' && (
              <div data-testid="application-timeline" className="space-y-3">
                {dashboard.timeline.length === 0 ? (
                  <p className="text-xs text-slate-500">No application milestones recorded yet.</p>
                ) : (
                  <ol className="relative border-l-2 border-slate-200 ml-2.5 space-y-4 pl-6">
                    {dashboard.timeline.map((ev) => {
                      const formattedTime = formatTimestamp(ev.occurred_at);
                      const dotClass =
                        ev.status === 'completed'
                          ? 'bg-emerald-500 border-emerald-200'
                          : ev.status === 'action_required' || ev.status === 'rejected'
                            ? 'bg-rose-500 border-rose-200'
                            : 'bg-amber-500 border-amber-200 animate-pulse';
                      return (
                        <li key={ev.id} className="relative">
                          <span
                            className={`absolute -left-[31px] top-1 w-3.5 h-3.5 rounded-full border-2 ${dotClass}`}
                          />
                          <div className="p-3 rounded-xl border border-slate-200 bg-slate-50/60">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-xs font-bold text-slate-900">{ev.title}</span>
                              {formattedTime ? (
                                <span className="text-[11px] font-medium text-slate-500">
                                  {formattedTime}
                                </span>
                              ) : (
                                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-100 text-amber-800">
                                  Current Stage
                                </span>
                              )}
                            </div>
                            <p className="text-xs text-slate-600 mt-1">{ev.description}</p>
                            {ev.actor_label && (
                              <p className="text-[11px] text-slate-400 mt-1">Actor: {ev.actor_label}</p>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ol>
                )}
              </div>
            )}

            {/* TAB 3: Profile Summary & Private Documents */}
            {dashboardTab === 'documents' && (
              <div className="space-y-4">
                {dashboard.application && (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs p-4 rounded-xl bg-slate-50 border border-slate-200">
                    <div>
                      <span className="text-slate-400 block text-[11px]">Official Contact</span>
                      <span className="font-semibold text-slate-900">
                        {dashboard.application.official_email}
                      </span>
                      <span className="block text-slate-600">{dashboard.application.official_phone}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[11px]">Registered Location</span>
                      <span className="font-semibold text-slate-900">
                        {dashboard.application.city}, {dashboard.application.state} ({dashboard.application.postal_code})
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[11px]">Primary Representative</span>
                      <span className="font-semibold text-slate-900">
                        {dashboard.application.primary_representative_name}
                      </span>
                      <span className="block text-slate-600">
                        {dashboard.application.primary_representative_designation}
                      </span>
                    </div>
                  </div>
                )}

                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Stored Compliance Documents ({dashboard.application?.documents?.length ?? 0})
                  </h3>
                  {(dashboard.application?.documents?.length ?? 0) === 0 ? (
                    <p className="text-xs text-slate-500">No compliance documents uploaded yet.</p>
                  ) : (
                    dashboard.application!.documents.map((doc) => (
                      <div
                        key={doc.id}
                        className="p-3 rounded-xl border border-slate-200 flex items-center justify-between gap-3 text-xs bg-white"
                      >
                        <div className="min-w-0">
                          <p className="font-bold text-slate-900 truncate">{doc.file_name}</p>
                          <p className="text-[11px] text-slate-500">
                            {doc.document_type.replace(/_/g, ' ')} • {(doc.file_size_bytes / 1024).toFixed(1)} KB •{' '}
                            Uploaded {new Date(doc.created_at).toLocaleDateString()}
                          </p>
                        </div>
                        <a
                          href={new UniteCareApiClient({
                            baseUrl: typeof window !== 'undefined' ? '' : undefined,
                          }).getDocumentDownloadUrl(
                            dashboard.application!.id,
                            doc.id
                          )}
                          download
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 font-semibold shrink-0"
                        >
                          <Download className="w-3.5 h-3.5" />
                          <span>{t.download || 'Download'}</span>
                        </a>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}

            {/* TAB 4: Notifications & Operational Modules */}
            {dashboardTab === 'notifications' && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="space-y-2.5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                    <Bell className="w-3.5 h-3.5 text-teal-600" />
                    <span>Status Notifications</span>
                  </h3>
                  {dashboard.notifications.length === 0 ? (
                    <p className="text-xs text-slate-500">No notifications at this time.</p>
                  ) : (
                    dashboard.notifications.map((n) => (
                      <div
                        key={n.id}
                        className="p-3.5 rounded-xl border border-slate-200 bg-slate-50 text-xs space-y-1"
                      >
                        <p className="font-bold text-slate-900">{n.title}</p>
                        <p className="text-slate-600">{n.message}</p>
                        {n.action_route && n.action_label && (
                          <Link
                            href={n.action_route}
                            className="inline-flex items-center gap-1 text-teal-700 font-bold hover:underline pt-1"
                          >
                            <span>{n.action_label}</span>
                            <ArrowRight className="w-3 h-3" />
                          </Link>
                        )}
                      </div>
                    ))
                  )}
                </div>

                <div className="space-y-2.5">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                    <Lock className="w-3.5 h-3.5 text-amber-600" />
                    <span>Operational Modules</span>
                  </h3>
                  {dashboard.operational_summary.permitted_modules.map((mod) => (
                    <div
                      key={mod.key}
                      className="p-3 rounded-xl border border-slate-200 bg-white flex items-center justify-between gap-3 text-xs"
                    >
                      <div>
                        <p className="font-bold text-slate-900">{mod.label}</p>
                        <p className="text-[11px] text-slate-500">
                          {mod.enabled ? mod.description : mod.locked_reason}
                        </p>
                      </div>
                      {mod.enabled ? (
                        <Link
                          href={mod.route}
                          className="px-2.5 py-1 rounded bg-teal-600 text-white font-semibold shrink-0"
                        >
                          Open
                        </Link>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 text-slate-500 text-[10px] font-bold shrink-0">
                          <Lock className="w-3 h-3" />
                          Locked
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Metrics Banner */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 my-6">
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-semibold text-slate-500">Total Submissions</div>
          <div className="text-2xl font-black text-slate-900 mt-1">{counts.total}</div>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="text-xs font-semibold text-sky-600">Awaiting Review</div>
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

      {/* Path A Membership Requests Section */}
      {!loading && membershipRequests.length > 0 && (
        <div
          data-testid="my-membership-requests-section"
          className="mb-8 space-y-3"
        >
          <div className="flex items-center gap-2">
            <Users className="w-4 h-4 text-teal-600" />
            <h2 className="text-base font-bold text-slate-900">
              My NGO Membership Applications ({membershipRequests.length})
            </h2>
          </div>

          <div className="space-y-3">
            {membershipRequests.map((req) => (
              <div
                key={req.id}
                className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
              >
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-base font-bold text-slate-900">
                      {req.organization_name || `NGO ${req.organization_id.slice(0, 8)}`}
                    </span>
                    {getStatusBadge(req.status)}
                  </div>
                  <div className="text-xs text-slate-600 flex flex-wrap items-center gap-x-4 gap-y-1">
                    <span>
                      Applicant: <strong>{req.applicant_full_name}</strong> ({req.applicant_email})
                    </span>
                    <span className="capitalize">
                      Requested Role: <strong>{req.requested_role.replace(/_/g, ' ')}</strong>
                    </span>
                    {req.assigned_role && (
                      <span className="capitalize text-emerald-700">
                        Assigned Role: <strong>{req.assigned_role.replace(/_/g, ' ')}</strong>
                      </span>
                    )}
                    <span>
                      Submitted: {new Date(req.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  {req.decision_reason && (
                    <p className="text-xs text-slate-600 bg-slate-50 px-3 py-1.5 rounded-lg border border-slate-200">
                      <strong>NGO Administrator Note:</strong> {req.decision_reason}
                    </p>
                  )}
                </div>

                {req.status === 'approved' && (() => {
                  const effectiveRole = (req.assigned_role || req.requested_role || '').toLowerCase();
                  if (effectiveRole === 'volunteer') {
                    return (
                      <span className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        <span>Active NGO Volunteer</span>
                      </span>
                    );
                  }
                  const workspaceHref =
                    effectiveRole === 'needs_officer' ? '/officer/overview' : '/overview';
                  return (
                    <Link
                      href={workspaceHref}
                      className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition-colors"
                    >
                      <span>
                        {effectiveRole === 'needs_officer'
                          ? 'Open Needs Officer Workspace →'
                          : 'Open NGO Workspace →'}
                      </span>
                    </Link>
                  );
                })()}
              </div>
            ))}
          </div>
        </div>
      )}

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
      {!loading && !error && filteredApplications.length === 0 && membershipRequests.length === 0 && (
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
              ? 'You have not submitted an application to join an existing NGO or registered a new NGO yet.'
              : 'Try clearing your search query or changing the status filter to see other applications.'}
          </p>
          {applications.length === 0 ? (
            <Link
              href="/register"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors"
            >
              <PlusCircle className="w-4 h-4" />
              <span>Join or Register an NGO</span>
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
                    {app.reviewed_at && (
                      <div className="flex items-center gap-1">
                        <Building2 className="w-3.5 h-3.5 text-slate-400" />
                        <span>
                          Reviewed: {new Date(app.reviewed_at).toLocaleDateString()}
                        </span>
                      </div>
                    )}
                  </div>
                </div>

                {/* Action Button */}
                <div className="flex items-center gap-2 shrink-0">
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
