'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  BellRing,
  CheckCircle2,
  CheckSquare,
  ClipboardList,
  FileEdit,
  Inbox,
  Layers,
  Loader2,
  Sparkles,
} from 'lucide-react';
import type { MatchingEngineStatusResponse } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';

export function OfficerWorkflowBar() {
  const pathname = usePathname() || '';
  const { context, counts, selectedBranchId } = useOfficerWorkspace();
  const [matchingStatus, setMatchingStatus] = useState<MatchingEngineStatusResponse | null>(
    null
  );

  useEffect(() => {
    let active = true;
    const pollStatus = async () => {
      try {
        const res = await apiClient.needsOfficer.getMatchingStatus(
          selectedBranchId || undefined
        );
        if (active) setMatchingStatus(res);
      } catch {
        // Non-blocking unobtrusive status indicator
      }
    };
    void pollStatus();
    const timer = setInterval(() => {
      void pollStatus();
    }, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selectedBranchId]);

  const stages = [
    {
      key: 'requests',
      step: 1,
      label: 'Need Requests',
      href: '/officer/requests',
      icon: ClipboardList,
      active: pathname.startsWith('/officer/requests'),
      badge:
        (counts?.need_requests_pending_count ?? 0) +
        (counts?.need_requests_inquiry_count ?? 0),
    },
    {
      key: 'incoming',
      step: 2,
      label: 'Field Submissions',
      href: '/officer/submissions',
      icon: Inbox,
      active: pathname.startsWith('/officer/submissions'),
      badge: counts?.new_submissions_awaiting_review ?? 0,
    },
    {
      key: 'groups',
      step: 3,
      label: 'Assessment & Similarity',
      href: '/officer/groups',
      icon: Layers,
      active: pathname.startsWith('/officer/groups'),
      badge: matchingStatus?.suggested_clusters_count ?? 0,
    },
    {
      key: 'drafts',
      step: 4,
      label: 'Need Drafts',
      href: '/officer/drafts',
      icon: FileEdit,
      active: pathname.startsWith('/officer/drafts'),
      badge: counts?.drafts_in_progress ?? 0,
    },
    ...(context?.can_access_approval_queue
      ? [
          {
            key: 'approvals',
            step: 5,
            label: 'Finalization',
            href: '/officer/approvals',
            icon: CheckSquare,
            active: pathname.startsWith('/officer/approvals'),
            badge: counts?.needs_awaiting_approval ?? 0,
          },
        ]
      : []),
  ];

  const isProcessing =
    (matchingStatus?.queued_jobs ?? 0) + (matchingStatus?.running_jobs ?? 0) > 0;
  const finalizedAlerts = matchingStatus?.finalized_group_alerts_count ?? 0;

  return (
    <div
      data-testid="officer-unified-workflow-bar"
      className="bg-white border border-slate-200 rounded-xl px-4 py-3 shadow-xs flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3"
    >
      <nav aria-label="Needs Officer 3-Stage Workflow" className="flex flex-wrap items-center gap-2">
        {stages.map((st, idx) => {
          const Icon = st.icon;
          return (
            <React.Fragment key={st.key}>
              <Link
                href={st.href}
                data-testid={`workflow-stage-${st.key}`}
                className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  st.active
                    ? 'bg-teal-600 text-white border-teal-600 shadow-xs'
                    : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                }`}
              >
                <span
                  className={`w-4 h-4 rounded-full text-[10px] font-bold flex items-center justify-center ${
                    st.active ? 'bg-white/20 text-white' : 'bg-slate-200 text-slate-700'
                  }`}
                >
                  {st.step}
                </span>
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span>{st.label}</span>
                {st.badge > 0 && (
                  <span
                    className={`px-1.5 py-0.2 rounded-full text-[10px] font-bold ${
                      st.active
                        ? 'bg-white/25 text-white'
                        : 'bg-amber-100 text-amber-900'
                    }`}
                  >
                    {st.badge}
                  </span>
                )}
              </Link>
              {idx < stages.length - 1 && (
                <span className="text-slate-300 text-xs select-none" aria-hidden="true">
                  →
                </span>
              )}
            </React.Fragment>
          );
        })}
      </nav>

      {/* Unobtrusive Live Background Matching Indicator */}
      <div
        data-testid="matching-live-status"
        className="flex flex-wrap items-center gap-2 text-[11px]"
      >
        {isProcessing ? (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-sky-50 border border-sky-200 text-sky-800 font-semibold">
            <Loader2 className="w-3 h-3 animate-spin" />
            Matching in progress
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 font-semibold">
            <CheckCircle2 className="w-3 h-3" />
            Matches updated
          </span>
        )}
        {(matchingStatus?.suggested_clusters_count ?? 0) > 0 && (
          <Link
            href="/officer/groups"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-900 font-semibold hover:bg-amber-100"
          >
            <Sparkles className="w-3 h-3" />
            {matchingStatus?.suggested_clusters_count} suggested cluster
            {matchingStatus?.suggested_clusters_count === 1 ? '' : 's'}
          </Link>
        )}
        {finalizedAlerts > 0 && (
          <Link
            href="/officer/groups"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-rose-50 border border-rose-200 text-rose-800 font-semibold hover:bg-rose-100"
          >
            <BellRing className="w-3 h-3" />
            {finalizedAlerts} new related report{finalizedAlerts === 1 ? '' : 's'} found
          </Link>
        )}
      </div>
    </div>
  );
}
