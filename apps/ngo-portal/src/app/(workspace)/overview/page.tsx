'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import {
  Users,
  MailCheck,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  Building2,
  GitFork,
  Award,
  Bell,
  Clock,
  RefreshCw,
  UserCheck,
  Lock,
  Activity,
} from 'lucide-react';
import type { NgoDashboardResponse } from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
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

export default function OverviewPage() {
  const { organization, dashboard: contextDashboard } = useAuth();
  const [dashboard, setDashboard] = useState<NgoDashboardResponse | null>(
    contextDashboard ?? null
  );
  const [loadingDashboard, setLoadingDashboard] = useState(false);

  const fetchOrgDashboard = useCallback(async () => {
    if (!organization?.id) return;
    if (typeof apiClient.getOrganizationDashboard !== 'function') return;
    setLoadingDashboard(true);
    try {
      const data = await apiClient.getOrganizationDashboard(organization.id);
      if (data) {
        setDashboard(data);
      }
    } catch {
      // Keep context dashboard fallback if endpoint unavailable in isolated unit tests
    } finally {
      setLoadingDashboard(false);
    }
  }, [organization?.id]);

  useEffect(() => {
    if (contextDashboard) {
      setDashboard(contextDashboard);
    }
  }, [contextDashboard]);

  useEffect(() => {
    fetchOrgDashboard();
  }, [fetchOrgDashboard]);

  const orgName =
    dashboard?.organization?.display_name ||
    dashboard?.organization?.name ||
    organization?.display_name ||
    organization?.name ||
    'NGO Operational Workspace';

  const officialReference =
    dashboard?.organization?.official_reference ||
    (organization?.id ? `UC-NGO-${organization.id.slice(0, 8).toUpperCase()}` : null);

  const verifiedAt = dashboard?.organization?.verified_at || organization?.verified_at || null;
  const registrationNumber =
    dashboard?.organization?.registration_number || organization?.registration_number || null;

  const opSummary = dashboard?.operational_summary;
  const progress = dashboard?.progress;
  const achievements = dashboard?.achievements ?? [];
  const recentActivity = dashboard?.recent_activity ?? [];
  const notifications = dashboard?.notifications ?? [];

  const activeAdminsCount = opSummary?.active_administrators_count ?? 0;
  const activeOwnersCount = opSummary?.active_owners_count ?? 0;
  const activeMembersCount = opSummary?.active_members_count ?? 0;
  const pendingInvitationsCount = opSummary?.pending_invitations_count ?? 0;
  const pendingMembershipCount = opSummary?.pending_membership_requests_count ?? 0;
  const activeBranchesCount = opSummary?.active_branches_count ?? 0;
  const totalBranchesCount = opSummary?.total_branches_count ?? 0;
  const profileCompletionPct = progress?.profile_completion_percent ?? null;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Verified NGO Header Banner */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              data-testid="verified-org-badge"
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 text-xs font-bold"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>Verified Organization</span>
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
                Verified on <strong className="text-slate-700">{formatDisplayDate(verifiedAt)}</strong>
              </span>
            )}
          </div>

          <h1 className="text-2xl font-bold text-slate-900">
            Organization Overview & Governance
          </h1>
          <p className="text-sm text-slate-500">
            Operational organization core, branch network, and governance lifecycle for{' '}
            <span className="font-semibold text-slate-800">{orgName}</span>
            {registrationNumber ? (
              <>
                {' '}
                • Reg # <code className="text-xs bg-slate-100 px-1.5 py-0.5 rounded">{registrationNumber}</code>
              </>
            ) : null}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={fetchOrgDashboard}
            disabled={loadingDashboard}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingDashboard ? 'animate-spin' : ''}`} />
            <span>Refresh Data</span>
          </button>
          <Link
            href="/administrators"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <UserCheck className="w-3.5 h-3.5" />
            <span>Membership Requests ({pendingMembershipCount})</span>
          </Link>
        </div>
      </div>

      {/* Real Persisted Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Branch Directory
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1" data-testid="metric-branches">
                {opSummary ? `${activeBranchesCount} Active` : 'Active'}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {opSummary
                  ? `${totalBranchesCount} total${opSummary.headquarters_city ? ` • HQ: ${opSummary.headquarters_city}` : ''}`
                  : 'Regional Operations'}
              </p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center">
              <GitFork className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">Regional Operations</span>
            <Link
              href="/branches"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>Manage Branches</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Organization Profile
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1" data-testid="metric-profile-completion">
                {profileCompletionPct !== null ? `${profileCompletionPct}%` : 'Verified'}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {progress
                  ? `${progress.profile_completed_fields} of ${progress.profile_total_fields} fields complete`
                  : 'HQ Core Profile'}
              </p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-sky-50 text-sky-600 flex items-center justify-center">
              <Building2 className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">Legal & Verification</span>
            <Link
              href="/profile"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>View Profile</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Active Administrators
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1" data-testid="metric-active-admins">
                {activeAdminsCount}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {activeOwnersCount} owner(s) • {activeMembersCount} total member(s)
              </p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center">
              <Users className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">Role & Scope Grants</span>
            <Link
              href="/administrators"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>View Directory</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Pending Invitations
              </p>
              <p
                className="text-2xl font-bold text-amber-600 mt-1"
                data-testid="metric-pending-invitations"
              >
                {pendingInvitationsCount}
              </p>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {pendingMembershipCount} pending membership request(s)
              </p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
              <MailCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">7-day automatic expiry</span>
            <Link
              href="/invitations"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>Manage Invitations</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </div>

      {/* Verified Achievements & Milestones (Strictly Factual, DB-Backed) */}
      <section
        id="achievements"
        data-testid="verified-achievements-section"
        className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4"
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center">
              <Award className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Verified NGO Achievements & Milestones
              </h2>
              <p className="text-xs text-slate-500">
                Factual organizational milestones derived strictly from verified UniteCare database records.
              </p>
            </div>
          </div>
          <span className="text-xs font-semibold text-slate-500">
            {achievements.length} Verified Milestone{achievements.length === 1 ? '' : 's'}
          </span>
        </div>

        {achievements.length === 0 ? (
          <div
            data-testid="achievements-empty-state"
            className="p-5 rounded-xl bg-slate-50 border border-dashed border-slate-300 text-center text-xs text-slate-600"
          >
            <p className="font-semibold text-slate-800">No operational milestones recorded yet</p>
            <p className="mt-1 max-w-xl mx-auto">
              {dashboard?.achievements_empty_message ||
                'As your verified NGO activates branches, onboards approved team members, and records qualifying activities, each verified milestone will appear here automatically.'}
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {achievements.map((item) => (
              <div
                key={item.key}
                data-testid={`achievement-card-${item.key}`}
                className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 hover:border-teal-300 transition-colors flex flex-col justify-between gap-3"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-teal-50 text-teal-800 border border-teal-200">
                      {item.category}
                    </span>
                    {item.metric_value && (
                      <span className="text-xs font-bold text-emerald-700">{item.metric_value}</span>
                    )}
                  </div>
                  <h3 className="text-sm font-bold text-slate-900">{item.title}</h3>
                  <p className="text-xs text-slate-600 leading-relaxed">{item.description}</p>
                </div>
                <div className="pt-2 border-t border-slate-200/80 flex items-center justify-between text-[11px] text-slate-500">
                  <span>Achieved {formatDisplayDate(item.achieved_at)}</span>
                  <span className="font-mono text-[10px] text-slate-400">
                    {item.source_record_type}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Operational Modules, Recent Activity & Notifications */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Permitted Operational Modules */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="text-base font-bold text-slate-900">Permitted Operational Modules</h2>
            <span className="text-[11px] font-semibold text-teal-700 bg-teal-50 px-2.5 py-0.5 rounded-full border border-teal-200">
              Role-Scoped Access
            </span>
          </div>
          <div className="space-y-2.5">
            {(opSummary?.permitted_modules ?? []).length === 0 ? (
              <p className="text-xs text-slate-500">
                Use the workspace navigation menu to access your permitted operational modules.
              </p>
            ) : (
              opSummary!.permitted_modules.map((mod) => (
                <div
                  key={mod.key}
                  className={`p-3.5 rounded-xl border flex items-center justify-between gap-3 ${
                    mod.enabled
                      ? 'border-slate-200 bg-white'
                      : 'border-slate-200 bg-slate-50 opacity-75'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-slate-900">{mod.label}</span>
                      {!mod.enabled && <Lock className="w-3.5 h-3.5 text-slate-400" />}
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {mod.enabled ? mod.description : mod.locked_reason || mod.description}
                    </p>
                  </div>
                  {mod.enabled ? (
                    <Link
                      href={mod.route}
                      className="px-3 py-1.5 rounded-lg bg-teal-50 hover:bg-teal-100 text-teal-800 text-xs font-semibold shrink-0 transition-colors"
                    >
                      Open →
                    </Link>
                  ) : (
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 shrink-0">
                      Restricted
                    </span>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        {/* Notifications & Recent Activity */}
        <div id="notifications" className="space-y-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3">
            <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
              <Bell className="w-4 h-4 text-teal-600" />
              <h2 className="text-base font-bold text-slate-900">Notifications</h2>
            </div>
            {notifications.length === 0 ? (
              <p className="text-xs text-slate-500">No pending notifications for your NGO.</p>
            ) : (
              <div className="space-y-2.5">
                {notifications.map((notif) => (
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
              <h2 className="text-base font-bold text-slate-900">Recent Persisted Activity</h2>
            </div>
            {recentActivity.length === 0 ? (
              <p className="text-xs text-slate-500">No recent organizational events recorded yet.</p>
            ) : (
              <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
                {recentActivity.slice(0, 8).map((act) => (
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

      {/* Architecture & Security Highlights Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900">
          UniteCare Architecture & Security Highlights
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-100">
            <CheckCircle2 className="w-5 h-5 text-teal-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-slate-800">Organization & Branch Core</p>
              <p className="text-xs text-slate-600 mt-0.5">
                Strict multi-tenant organization scoping, branch operational lifecycle management, and server-computed capabilities.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-100">
            <CheckCircle2 className="w-5 h-5 text-teal-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-slate-800">Decoupled Multi-Ownership</p>
              <p className="text-xs text-slate-600 mt-0.5">
                Organizational ownership is cleanly separated from technical role grants. NGOs support multiple concurrent co-owners, primary representation, and audited transfers.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-100">
            <ShieldCheck className="w-5 h-5 text-teal-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-slate-800">Secure Invitation Security</p>
              <p className="text-xs text-slate-600 mt-0.5">
                Raw 32-byte cryptographically secure tokens are never stored plain text in the database. Tokens are hashed with SHA-256 and rotated on resend.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
