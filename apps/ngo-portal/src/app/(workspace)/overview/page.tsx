'use client';

import React, { useEffect, useState, useCallback, useMemo } from 'react';
import Link from 'next/link';
import {
  ArrowRight,
  CheckCircle2,
  GitFork,
  Bell,
  Clock,
  RefreshCw,
  UserCheck,
  Activity,
  HeartHandshake,
  ClipboardCheck,
  Handshake,
  MailCheck,
  AlertCircle,
  Loader2,
  ShieldCheck,
  Users,
  Inbox,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NgoDashboardResponse,
} from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';

function formatDisplayDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function formatStatusLabel(rawStatus?: string | null): string {
  if (!rawStatus) return 'Unavailable';
  return rawStatus
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export default function OverviewPage() {
  const { organization, dashboard: contextDashboard } = useAuth();
  const { t } = useLanguage();
  const [dashboard, setDashboard] = useState<NgoDashboardResponse | null>(
    contextDashboard ?? null
  );
  const [loadingDashboard, setLoadingDashboard] = useState(!contextDashboard);
  const [dashboardError, setDashboardError] = useState<string | null>(null);

  const fetchOrgDashboard = useCallback(async () => {
    if (!organization?.id) {
      setLoadingDashboard(false);
      return;
    }
    if (typeof apiClient.getOrganizationDashboard !== 'function') {
      setLoadingDashboard(false);
      return;
    }
    setLoadingDashboard(true);
    setDashboardError(null);
    try {
      const data = await apiClient.getOrganizationDashboard(organization.id);
      if (data) {
        setDashboard(data);
      }
    } catch (err) {
      setDashboardError(
        getSafeUserErrorMessage(
          err,
          'Unable to load the latest organization dashboard summary. Please try again.'
        )
      );
    } finally {
      setLoadingDashboard(false);
    }
  }, [organization?.id]);

  useEffect(() => {
    if (contextDashboard) {
      setDashboard(contextDashboard);
      setLoadingDashboard(false);
    }
  }, [contextDashboard]);

  useEffect(() => {
    fetchOrgDashboard();
  }, [fetchOrgDashboard]);

  const moduleEnabledMap = useMemo(() => {
    const modules = dashboard?.operational_summary?.permitted_modules ?? [];
    return new Map(modules.map((m) => [m.key, m.enabled]));
  }, [dashboard?.operational_summary?.permitted_modules]);

  const isModuleEnabled = useCallback(
    (key: string): boolean => {
      if (moduleEnabledMap.has(key)) {
        return Boolean(moduleEnabledMap.get(key));
      }
      return Boolean(organization && organization.status === 'active');
    },
    [moduleEnabledMap, organization]
  );

  const canViewBranches =
    organization?.capabilities?.can_view_branches !== false && isModuleEnabled('branches');
  const canViewMembershipRequests = isModuleEnabled('membership_requests');
  const canManageGovernance = isModuleEnabled('governance');
  const canViewAdmins = isModuleEnabled('administrators');
  const canAccessNeedPool = isModuleEnabled('need_pool');
  const canAccessActiveNeeds = isModuleEnabled('active_needs');

  const orgName =
    dashboard?.organization?.display_name ||
    dashboard?.organization?.name ||
    organization?.display_name ||
    organization?.name ||
    'NGO Operational Workspace';

  const orgStatus =
    dashboard?.organization?.status || organization?.status || null;
  const verificationStatus =
    dashboard?.organization?.verification_status ||
    organization?.verification_status ||
    null;

  const officialReference =
    dashboard?.organization?.official_reference ||
    (organization?.id ? `UC-NGO-${organization.id.slice(0, 8).toUpperCase()}` : null);

  const verifiedAt = dashboard?.organization?.verified_at || organization?.verified_at || null;
  const registrationNumber =
    dashboard?.organization?.registration_number || organization?.registration_number || null;

  const opSummary = dashboard?.operational_summary ?? null;
  const recentActivity = dashboard?.recent_activity ?? [];

  // Filter notifications so unauthorized links are never surfaced
  const visibleNotifications = useMemo(() => {
    const raw = dashboard?.notifications ?? [];
    return raw.filter((notif) => {
      if (notif.action_route === '/membership-requests' && !canViewMembershipRequests) {
        return false;
      }
      if (notif.action_route === '/branches' && !canViewBranches) {
        return false;
      }
      if (notif.action_route === '/invitations' && !canManageGovernance) {
        return false;
      }
      return true;
    });
  }, [
    dashboard?.notifications,
    canViewMembershipRequests,
    canViewBranches,
    canManageGovernance,
  ]);

  const activeBranchesCount = opSummary?.active_branches_count;
  const totalBranchesCount = opSummary?.total_branches_count;
  const standbyBranchesCount = opSummary?.standby_branches_count;
  const activeAdminsCount = opSummary?.active_administrators_count;
  const activeOwnersCount = opSummary?.active_owners_count;
  const activeMembersCount = opSummary?.active_members_count;
  const pendingMembershipCount = opSummary?.pending_membership_requests_count;
  const pendingInvitationsCount = opSummary?.pending_invitations_count;

  const needPoolCount =
    typeof opSummary?.need_pool_count === 'number' ? opSummary.need_pool_count : null;
  const activeNeedsCount =
    typeof opSummary?.active_needs_count === 'number' ? opSummary.active_needs_count : null;
  const pendingCollaborationsCount =
    typeof opSummary?.pending_collaboration_requests_count === 'number'
      ? opSummary.pending_collaboration_requests_count
      : null;

  const totalPendingAdminRequests =
    opSummary
      ? (canViewMembershipRequests ? (pendingMembershipCount ?? 0) : 0) +
        (canManageGovernance ? (pendingInvitationsCount ?? 0) : 0)
      : null;

  // Initial loading state when no dashboard data is cached yet
  if (loadingDashboard && !dashboard) {
    return (
      <div
        className="max-w-7xl mx-auto py-16 flex flex-col items-center justify-center text-center space-y-3"
        role="status"
        aria-live="polite"
        data-testid="dashboard-loading-state"
      >
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
        <p className="text-sm font-semibold text-slate-800">
          Loading organization dashboard...
        </p>
        <p className="text-xs text-slate-500">
          Fetching real-time organization, branch, and community needs summaries.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="ngo-overview-page">
      {/* Error Alert Banner (full error or non-blocking refresh error) */}
      {dashboardError && (
        <div
          role="alert"
          data-testid="dashboard-error-state"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-rose-900"
        >
          <div className="flex items-start gap-2.5 text-xs">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">Dashboard data could not be refreshed</p>
              <p className="mt-0.5 text-rose-800">{dashboardError}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={fetchOrgDashboard}
            disabled={loadingDashboard}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-white border border-rose-300 hover:bg-rose-100 text-xs font-semibold text-rose-800 shrink-0 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingDashboard ? 'animate-spin' : ''}`} />
            <span>Retry</span>
          </button>
        </div>
      )}

      {/* Organization Header Banner */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              data-testid="verified-org-badge"
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 text-xs font-bold"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>
                {verificationStatus === 'verified' && orgStatus === 'active'
                  ? t.overview_verified_badge || 'Verified & Active NGO'
                  : formatStatusLabel(orgStatus)}
              </span>
            </span>
            {officialReference && (
              <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200 font-mono text-[11px] font-semibold">
                {officialReference}
              </span>
            )}
            {verifiedAt && (
              <span
                data-testid="verified-date-badge"
                className="text-xs text-slate-500 font-medium"
              >
                {t.verified || 'Verified'}{' '}
                <strong className="text-slate-700">{formatDisplayDate(verifiedAt)}</strong>
              </span>
            )}
          </div>

          <h1 className="text-2xl font-bold text-slate-900">{orgName}</h1>
          <p className="text-sm text-slate-500">
            {t.overview_subtitle ||
              'Operational overview of your organization standing, active branches, pending requests, and community needs.'}
            {registrationNumber ? (
              <>
                {' '}
                • Reg #{' '}
                <code className="text-xs bg-slate-100 px-1.5 py-0.5 rounded">
                  {registrationNumber}
                </code>
              </>
            ) : null}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={fetchOrgDashboard}
            disabled={loadingDashboard}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingDashboard ? 'animate-spin' : ''}`} />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
          {canAccessNeedPool && (
            <Link
              href="/needs/pool"
              data-testid="overview-need-pool-cta"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
            >
              <HeartHandshake className="w-3.5 h-3.5" />
              <span>{t.nav_need_pool || 'Need Pool'}</span>
            </Link>
          )}
        </div>
      </div>

      {/* SECTION 1: Organization Summary */}
      <section aria-labelledby="org-summary-heading" data-testid="dashboard-org-summary">
        <div className="flex items-center justify-between mb-3">
          <h2
            id="org-summary-heading"
            className="text-xs font-bold uppercase tracking-wider text-slate-500"
          >
            {t.overview_org_summary_title || 'Organization Summary'}
          </h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Organization Status */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Organization Status
                </p>
                <p
                  className="text-xl font-bold text-slate-900 mt-1"
                  data-testid="metric-org-status"
                >
                  {formatStatusLabel(orgStatus)}
                </p>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  Verification: {formatStatusLabel(verificationStatus)}
                </p>
              </div>
              <div className="w-9 h-9 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
                <ShieldCheck className="w-5 h-5" />
              </div>
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end text-xs">
              <Link
                href="/profile"
                className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
              >
                <span>{t.nav_profile || 'Organization Profile'}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>

          {/* Active Branches */}
          {canViewBranches && (
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    {t.overview_kpi_branches || 'Active Branches'}
                  </p>
                  <p
                    className="text-2xl font-bold text-slate-900 mt-1"
                    data-testid="metric-branches"
                  >
                    {typeof activeBranchesCount === 'number'
                      ? activeBranchesCount
                      : 'Unavailable'}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    {opSummary
                      ? `${totalBranchesCount ?? 0} total${
                          typeof standbyBranchesCount === 'number' && standbyBranchesCount > 0
                            ? ` • ${standbyBranchesCount} standby`
                            : ''
                        }${opSummary.headquarters_city ? ` • HQ: ${opSummary.headquarters_city}` : ''}`
                      : 'Branch summary unavailable'}
                  </p>
                </div>
                <div className="w-9 h-9 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center shrink-0">
                  <GitFork className="w-5 h-5" />
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end text-xs">
                <Link
                  href="/branches"
                  className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
                >
                  <span>{t.nav_branches || 'Branches'}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          )}

          {/* Active Administrators */}
          {canViewAdmins && (
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    {t.overview_kpi_admins || 'Active Administrators'}
                  </p>
                  <p
                    className="text-2xl font-bold text-slate-900 mt-1"
                    data-testid="metric-active-admins"
                  >
                    {typeof activeAdminsCount === 'number'
                      ? activeAdminsCount
                      : 'Unavailable'}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    {opSummary
                      ? `${activeOwnersCount ?? 0} owner(s) • ${activeMembersCount ?? 0} active member(s)`
                      : 'Team summary unavailable'}
                  </p>
                </div>
                <div className="w-9 h-9 rounded-lg bg-sky-50 text-sky-600 flex items-center justify-center shrink-0">
                  <Users className="w-5 h-5" />
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end text-xs">
                <Link
                  href="/administrators"
                  className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
                >
                  <span>{t.nav_administrators || 'Administrators'}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          )}

          {/* Pending Administrative Requests (Permission-Scoped) */}
          {(canViewMembershipRequests || canManageGovernance) && (
            <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    {t.overview_kpi_pending_requests || 'Pending Requests'}
                  </p>
                  <p
                    className="text-2xl font-bold text-amber-600 mt-1"
                    data-testid="metric-pending-invitations"
                  >
                    {totalPendingAdminRequests !== null
                      ? totalPendingAdminRequests
                      : 'Unavailable'}
                  </p>
                  <p
                    className="text-[11px] text-slate-500 mt-0.5"
                    data-testid="metric-pending-requests"
                  >
                    {opSummary
                      ? [
                          canViewMembershipRequests
                            ? `${pendingMembershipCount ?? 0} join request(s)`
                            : null,
                          canManageGovernance
                            ? `${pendingInvitationsCount ?? 0} invitation(s)`
                            : null,
                        ]
                          .filter(Boolean)
                          .join(' • ')
                      : 'Pending requests unavailable'}
                  </p>
                </div>
                <div className="w-9 h-9 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
                  <MailCheck className="w-5 h-5" />
                </div>
              </div>
              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between gap-2 text-xs">
                {canManageGovernance ? (
                  <Link
                    href="/invitations"
                    className="text-slate-600 font-medium hover:text-slate-900"
                  >
                    {t.nav_invitations || 'Invitations'}
                  </Link>
                ) : (
                  <span />
                )}
                {canViewMembershipRequests && (
                  <Link
                    href="/membership-requests"
                    data-testid="overview-membership-requests-cta"
                    className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
                  >
                    <span>{t.nav_membership_requests || 'Membership Requests'}</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* SECTION 2: Needs Summary */}
      {(canAccessNeedPool || canAccessActiveNeeds) && (
        <section aria-labelledby="needs-summary-heading" data-testid="dashboard-needs-summary">
          <div className="flex items-center justify-between mb-3">
            <h2
              id="needs-summary-heading"
              className="text-xs font-bold uppercase tracking-wider text-slate-500"
            >
              {t.overview_needs_summary_title || 'Needs Summary'}
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {/* Available in Need Pool */}
            {canAccessNeedPool && (
              <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      {t.overview_kpi_need_pool || 'Available in Need Pool'}
                    </p>
                    <p
                      className="text-2xl font-bold text-slate-900 mt-1"
                      data-testid="metric-need-pool"
                    >
                      {needPoolCount !== null ? needPoolCount : 'Unavailable'}
                    </p>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {needPoolCount !== null
                        ? needPoolCount === 0
                          ? 'No open community needs right now'
                          : 'Eligible community needs open for collaboration'
                        : 'Need Pool count unavailable'}
                    </p>
                  </div>
                  <div className="w-9 h-9 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center shrink-0">
                    <HeartHandshake className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end text-xs">
                  <Link
                    href="/needs/pool"
                    className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
                  >
                    <span>Open Need Pool</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                </div>
              </div>
            )}

            {/* My Active Needs */}
            {canAccessActiveNeeds && (
              <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      {t.overview_kpi_active_needs || 'My Active Needs'}
                    </p>
                    <p
                      className="text-2xl font-bold text-teal-700 mt-1"
                      data-testid="metric-active-needs"
                    >
                      {activeNeedsCount !== null ? activeNeedsCount : 'Unavailable'}
                    </p>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {activeNeedsCount !== null
                        ? activeNeedsCount === 0
                          ? 'No active commitments yet'
                          : 'Accepted & in-progress NGO commitments'
                        : 'Active needs count unavailable'}
                    </p>
                  </div>
                  <div className="w-9 h-9 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
                    <ClipboardCheck className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end text-xs">
                  <Link
                    href="/needs/active"
                    className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
                  >
                    <span>View My Active Needs</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                </div>
              </div>
            )}

            {/* Pending Collaboration Requests */}
            {canAccessNeedPool && (
              <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-col justify-between">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      {t.overview_kpi_pending_collaborations || 'Pending Collaborations'}
                    </p>
                    <p
                      className="text-2xl font-bold text-amber-600 mt-1"
                      data-testid="metric-pending-collaborations"
                    >
                      {pendingCollaborationsCount !== null
                        ? pendingCollaborationsCount
                        : 'Unavailable'}
                    </p>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {pendingCollaborationsCount !== null
                        ? pendingCollaborationsCount === 0
                          ? 'No pending collaboration requests'
                          : 'Submitted requests awaiting approval'
                        : 'Collaboration request count unavailable'}
                    </p>
                  </div>
                  <div className="w-9 h-9 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center shrink-0">
                    <Handshake className="w-5 h-5" />
                  </div>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-end text-xs">
                  <Link
                    href="/needs/pool"
                    className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
                  >
                    <span>Review in Need Pool</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* SECTION 3: Quick Actions & Operational Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Quick Actions */}
        <section
          aria-labelledby="quick-actions-heading"
          data-testid="dashboard-quick-actions"
          className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4"
        >
          <div className="border-b border-slate-100 pb-3">
            <h2
              id="quick-actions-heading"
              className="text-base font-bold text-slate-900"
            >
              {t.overview_quick_actions_title || 'Quick Actions'}
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Direct shortcuts based on your active organization permissions.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {canAccessNeedPool && (
              <Link
                href="/needs/reporter-submissions"
                data-testid="quick-action-reporter-submissions"
                className="group p-4 rounded-xl border border-slate-200 hover:border-teal-300 hover:bg-teal-50/40 transition-colors flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between">
                  <Inbox className="w-5 h-5 text-indigo-600" />
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition-colors" />
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">Reporter Submissions</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Review and accept Independent Field Reporter submissions.
                  </p>
                </div>
              </Link>
            )}

            {canAccessNeedPool && (
              <Link
                href="/needs/pool"
                data-testid="quick-action-need-pool"
                className="group p-4 rounded-xl border border-slate-200 hover:border-teal-300 hover:bg-teal-50/40 transition-colors flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between">
                  <HeartHandshake className="w-5 h-5 text-teal-600" />
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition-colors" />
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">Open Need Pool</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Discover needs and request collaboration.
                  </p>
                </div>
              </Link>
            )}

            {canAccessActiveNeeds && (
              <Link
                href="/needs/active"
                data-testid="quick-action-active-needs"
                className="group p-4 rounded-xl border border-slate-200 hover:border-teal-300 hover:bg-teal-50/40 transition-colors flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between">
                  <ClipboardCheck className="w-5 h-5 text-emerald-600" />
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition-colors" />
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">View My Active Needs</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Track commitments and update progress.
                  </p>
                </div>
              </Link>
            )}

            {canViewBranches && (
              <Link
                href="/branches"
                data-testid="quick-action-branches"
                className="group p-4 rounded-xl border border-slate-200 hover:border-teal-300 hover:bg-teal-50/40 transition-colors flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between">
                  <GitFork className="w-5 h-5 text-sky-600" />
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition-colors" />
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">View Branches</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Inspect headquarters and regional branches.
                  </p>
                </div>
              </Link>
            )}

            {canViewMembershipRequests && (
              <Link
                href="/membership-requests"
                data-testid="quick-action-pending-requests"
                className="group p-4 rounded-xl border border-slate-200 hover:border-teal-300 hover:bg-teal-50/40 transition-colors flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between">
                  <UserCheck className="w-5 h-5 text-amber-600" />
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition-colors" />
                </div>
                <div>
                  <p className="text-sm font-bold text-slate-900">View Pending Requests</p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Review incoming membership applications
                    {typeof pendingMembershipCount === 'number'
                      ? ` (${pendingMembershipCount})`
                      : ''}
                    .
                  </p>
                </div>
              </Link>
            )}
          </div>
        </section>

        {/* Pending Alerts & Recent Activity */}
        <div className="space-y-6">
          <div
            id="notifications"
            className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3"
          >
            <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
              <Bell className="w-4 h-4 text-teal-600" />
              <h2 className="text-base font-bold text-slate-900">
                {t.overview_pending_actions_title || 'Pending Actions & Alerts'}
              </h2>
            </div>
            {visibleNotifications.length === 0 ? (
              <p
                className="text-xs text-slate-500"
                data-testid="dashboard-notifications-empty"
              >
                {t.overview_pending_actions_empty || 'No urgent pending actions right now.'}
              </p>
            ) : (
              <div className="space-y-2.5">
                {visibleNotifications.map((notif) => (
                  <div
                    key={notif.id}
                    className={`p-3 rounded-xl border text-xs flex items-start justify-between gap-3 ${
                      notif.severity === 'success'
                        ? 'bg-emerald-50/60 border-emerald-200 text-emerald-900'
                        : notif.severity === 'warning'
                          ? 'bg-amber-50/70 border-amber-200 text-amber-900'
                          : 'bg-sky-50/60 border-sky-200 text-sky-900'
                    }`}
                  >
                    <div>
                      <p className="font-bold">{notif.title}</p>
                      <p className="mt-0.5 opacity-90">{notif.message}</p>
                    </div>
                    {notif.action_route && notif.action_label && (
                      <Link
                        href={notif.action_route}
                        className="px-2.5 py-1 rounded-lg bg-white border border-current/20 font-semibold whitespace-nowrap shrink-0 hover:bg-slate-50"
                      >
                        {notif.action_label}
                      </Link>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3">
            <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
              <Activity className="w-4 h-4 text-teal-600" />
              <h2 className="text-base font-bold text-slate-900">
                {t.overview_recent_activity_title || 'Recent Activity'}
              </h2>
            </div>
            {recentActivity.length === 0 ? (
              <p className="text-xs text-slate-500" data-testid="dashboard-activity-empty">
                {t.overview_recent_activity_empty || 'No recorded organization activity yet.'}
              </p>
            ) : (
              <div className="space-y-2.5 max-h-56 overflow-y-auto pr-1">
                {recentActivity.slice(0, 5).map((act) => (
                  <div
                    key={act.id}
                    className="flex items-start justify-between gap-3 p-2.5 rounded-lg bg-slate-50 border border-slate-100 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-slate-800">{act.title}</p>
                      <p className="text-[11px] text-slate-600 mt-0.5">{act.description}</p>
                    </div>
                    <span className="text-[10px] text-slate-400 whitespace-nowrap shrink-0 flex items-center gap-1">
                      <Clock className="w-3 h-3" />
                      {formatDisplayDate(act.occurred_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
