'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  CheckSquare,
  ClipboardCheck,
  ClipboardList,
  Clock,
  FileEdit,
  Inbox,
  Layers,
  Loader2,
  MessageSquareWarning,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type OfficerOverviewResponse,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatActionLabel,
  formatOfficerDateTime,
  formatRoleLabel,
} from '@/components/officer/officer-utils';

export default function OfficerOverviewPage() {
  const { context, selectedBranchId, refreshCounts } = useOfficerWorkspace();
  const [data, setData] = useState<OfficerOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.getOverview(
        selectedBranchId ? { branch_id: selectedBranchId } : undefined
      );
      setData(res);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load the Needs Officer operational overview.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const handleRefresh = async () => {
    await Promise.all([loadOverview(), refreshCounts()]);
  };

  return (
    <div className="space-y-6">
      {/* Compact Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Officer Overview</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Operational work requiring attention for{' '}
            <span className="font-semibold text-slate-700">
              {context?.organization_name || 'your NGO'}
            </span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/officer/drafts/new?intake=ai"
            data-testid="overview-ai-need-intake-cta"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-700 hover:bg-teal-800 text-white text-xs font-semibold transition-colors shadow-xs"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>AI-Assisted Need Intake</span>
          </Link>
          <Link
            href="/officer/requests"
            data-testid="overview-open-requests-cta"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold transition-colors shadow-xs"
          >
            <ClipboardList className="w-3.5 h-3.5" />
            <span>Need Requests</span>
          </Link>
          <Link
            href="/officer/groups"
            data-testid="overview-open-groups-cta"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-teal-600 bg-teal-50 hover:bg-teal-100 text-teal-900 text-xs font-semibold transition-colors"
          >
            <Layers className="w-3.5 h-3.5 text-teal-700" />
            <span>Open Assessment Groups</span>
          </Link>
          <Link
            href="/officer/submissions"
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 transition-colors"
          >
            <Inbox className="w-3.5 h-3.5 text-slate-500" />
            <span>Field Submissions</span>
          </Link>
          <button
            type="button"
            onClick={handleRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Loading State */}
      {loading && !data && (
        <div
          role="status"
          className="bg-white rounded-xl border border-slate-200 p-10 flex flex-col items-center justify-center text-center"
        >
          <Loader2 className="w-6 h-6 text-teal-600 animate-spin mb-2" />
          <p className="text-xs text-slate-500">Loading operational summary...</p>
        </div>
      )}

      {/* Error State */}
      {error && (
        <div
          role="alert"
          className="bg-rose-50 border border-rose-200 rounded-xl p-4 flex items-start justify-between gap-3"
        >
          <div className="flex items-start gap-2.5 text-xs text-rose-800">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">Failed to load overview</p>
              <p className="mt-0.5">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleRefresh}
            className="px-3 py-1 rounded-lg bg-white border border-rose-300 text-rose-800 text-xs font-semibold hover:bg-rose-100 shrink-0"
          >
            Retry
          </button>
        </div>
      )}

      {/* Compact Operational Stat Cards */}
      {data && (
        <>
          <div
            data-testid="officer-overview-stats"
            className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5"
          >
            <Link
              href="/officer/requests"
              className="bg-white rounded-xl border border-slate-200 p-4 hover:border-teal-300 transition-colors shadow-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-slate-500">
                  Need Requests Pending
                </span>
                <ClipboardList className="w-4 h-4 text-teal-600 shrink-0" />
              </div>
              <p
                data-testid="stat-need-requests-pending"
                className="text-2xl font-bold text-slate-900 mt-2"
              >
                {data.counts.need_requests_pending_count ?? 0}
              </p>
              {(data.counts.need_requests_inquiry_count ?? 0) > 0 && (
                <p className="text-[11px] text-amber-800 font-medium mt-1">
                  {data.counts.need_requests_inquiry_count} awaiting inquiry reply
                </p>
              )}
            </Link>

            <Link
              href="/officer/submissions?status=submitted"
              className="bg-white rounded-xl border border-slate-200 p-4 hover:border-teal-300 transition-colors shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">
                  Submissions Awaiting Review
                </span>
                <Inbox className="w-4 h-4 text-sky-600" />
              </div>
              <p
                data-testid="stat-submissions-awaiting"
                className="text-2xl font-bold text-slate-900 mt-2"
              >
                {data.counts.new_submissions_awaiting_review}
              </p>
            </Link>

            <Link
              href="/officer/drafts"
              className="bg-white rounded-xl border border-slate-200 p-4 hover:border-teal-300 transition-colors shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">
                  Need Drafts In Progress
                </span>
                <FileEdit className="w-4 h-4 text-indigo-600" />
              </div>
              <p
                data-testid="stat-drafts-in-progress"
                className="text-2xl font-bold text-slate-900 mt-2"
              >
                {data.counts.drafts_in_progress}
              </p>
            </Link>

            <Link
              href="/officer/approvals"
              className="bg-white rounded-xl border border-slate-200 p-4 hover:border-teal-300 transition-colors shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">
                  Needs Awaiting Approval
                </span>
                <CheckSquare className="w-4 h-4 text-amber-600" />
              </div>
              <p
                data-testid="stat-needs-awaiting-approval"
                className="text-2xl font-bold text-slate-900 mt-2"
              >
                {data.counts.needs_awaiting_approval}
              </p>
            </Link>

            <Link
              href="/officer/submissions?status=clarification_required"
              className="bg-white rounded-xl border border-slate-200 p-4 hover:border-teal-300 transition-colors shadow-xs"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">
                  Requiring Clarification
                </span>
                <MessageSquareWarning className="w-4 h-4 text-rose-600" />
              </div>
              <p
                data-testid="stat-submissions-clarification"
                className="text-2xl font-bold text-slate-900 mt-2"
              >
                {data.counts.submissions_requiring_clarification}
              </p>
            </Link>
          </div>

          {/* Compact 7-Stage Pipeline Shortcuts */}
          <nav
            aria-label="Need Officer Workflow Shortcuts"
            data-testid="officer-workflow-shortcuts"
            className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wide">
                Current Operational Pipeline
              </h2>
              <span className="text-[11px] text-slate-500">
                Requests → Field Submissions → Assessment &amp; Grouping → Need Drafts → Human
                Finalization → Active Needs
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-2.5 text-xs">
              {[
                ...(context?.can_review_submissions !== false
                  ? [
                      {
                        step: '1',
                        title: 'Need Requests',
                        subtitle: `${data.counts.need_requests_pending_count ?? 0} pending triage`,
                        href: '/officer/requests',
                        icon: ClipboardList,
                        primary: (data.counts.need_requests_pending_count ?? 0) > 0,
                      },
                    ]
                  : []),
                {
                  step: '2',
                  title: 'Field Submissions',
                  subtitle: `${data.counts.new_submissions_awaiting_review} awaiting verify`,
                  href: '/officer/submissions',
                  icon: Inbox,
                  primary: false,
                },
                {
                  step: '3',
                  title: 'Assessment',
                  subtitle: 'Verify & inspect',
                  href: '/officer/submissions?status=under_review',
                  icon: CheckCircle2,
                  primary: false,
                },
                {
                  step: '4',
                  title: 'Similarity Grouping',
                  subtitle: 'Cluster & reconcile',
                  href: '/officer/groups',
                  icon: Layers,
                  primary: false,
                },
                {
                  step: '5',
                  title: 'Need Drafts',
                  subtitle: `${data.counts.drafts_in_progress} in progress`,
                  href: '/officer/drafts',
                  icon: FileEdit,
                  primary: false,
                },
                ...(context?.can_access_approval_queue !== false
                  ? [
                      {
                        step: '6',
                        title: 'Human Finalization',
                        subtitle: `${data.counts.needs_awaiting_approval} in queue`,
                        href: '/officer/approvals',
                        icon: CheckSquare,
                        primary: false,
                      },
                    ]
                  : []),
                {
                  step: '7',
                  title: 'My Active Needs',
                  subtitle: 'Approved delivery',
                  href: '/needs/active',
                  icon: ClipboardCheck,
                  primary: false,
                },
              ].map((s) => {
                const Icon = s.icon;
                return (
                  <Link
                    key={s.href}
                    href={s.href}
                    className={`flex items-center justify-between gap-2 px-3 py-2.5 rounded-lg border transition-colors ${
                      s.primary
                        ? 'bg-teal-50/70 border-teal-300 text-teal-950 hover:bg-teal-100/70'
                        : 'bg-slate-50/60 border-slate-200 text-slate-800 hover:bg-slate-100/70'
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="font-semibold flex items-center gap-1.5 break-words">
                        <Icon
                          className={`w-3.5 h-3.5 shrink-0 ${
                            s.primary ? 'text-teal-700' : 'text-slate-500'
                          }`}
                        />
                        <span>
                          {s.step}. {s.title}
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5 break-words">{s.subtitle}</p>
                    </div>
                    <ArrowRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                  </Link>
                );
              })}
            </div>
          </nav>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Priority Work List */}
            <section className="lg:col-span-2 bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">Priority Work</h2>
                <span className="text-[11px] text-slate-500">
                  Sorted by urgency &amp; recency
                </span>
              </div>
              {data.priority_items.length === 0 ? (
                <div
                  data-testid="officer-priority-empty"
                  className="p-8 text-center space-y-2"
                >
                  <p className="text-sm font-semibold text-slate-800">
                    No urgent pending items right now
                  </p>
                  <p className="text-xs text-slate-500 max-w-sm mx-auto">
                    New Field Submissions, Need Drafts, and Needs awaiting approval within your
                    authorized scope will appear here automatically.
                  </p>
                </div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.priority_items.map((item) => (
                    <li
                      key={`${item.item_type}-${item.id}`}
                      className="p-4 hover:bg-slate-50/70 transition-colors flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[item.urgency]}`}
                          >
                            {URGENCY_LABELS[item.urgency]}
                          </span>
                          <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wide">
                            {item.item_type.replace(/_/g, ' ')}
                          </span>
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">
                            {item.status.replace(/_/g, ' ')}
                          </span>
                        </div>
                        <p className="text-sm font-semibold text-slate-900 truncate">
                          {item.title}
                        </p>
                        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                          {item.locality_or_branch && <span>{item.locality_or_branch}</span>}
                          <span>{formatOfficerDateTime(item.occurred_at)}</span>
                          {typeof item.source_submissions_count === 'number' &&
                            item.source_submissions_count > 0 && (
                              <span>
                                {item.source_submissions_count} source submission
                                {item.source_submissions_count === 1 ? '' : 's'}
                              </span>
                            )}
                        </div>
                      </div>
                      <Link
                        href={item.target_route}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 shrink-0"
                      >
                        <span>Open</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Recent Activity List */}
            <section className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">Recent Activity</h2>
                <Clock className="w-4 h-4 text-slate-400" />
              </div>
              {data.recent_activity.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-500">
                  No recent officer actions recorded yet.
                </div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.recent_activity.map((ev) => (
                    <li key={ev.id} className="p-3.5 space-y-1">
                      <p className="text-xs font-semibold text-slate-800">
                        {formatActionLabel(ev.action)}
                      </p>
                      {ev.reason && (
                        <p className="text-[11px] text-slate-600 line-clamp-2">{ev.reason}</p>
                      )}
                      <div className="flex items-center justify-between text-[10px] text-slate-400">
                        <span>
                          {ev.actor_name} ({formatRoleLabel(ev.actor_role)})
                        </span>
                        <span>{formatOfficerDateTime(ev.created_at)}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
