'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { AlertCircle, GitFork, Loader2, ShieldAlert } from 'lucide-react';
import {
  OfficerWorkspaceProvider,
  useOfficerWorkspace,
} from '@/lib/officer-context';
import { OfficerWorkflowBar } from '@/components/officer/OfficerWorkflowBar';

function OfficerWorkspaceGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || '';
  const { context, selectedBranchId, setSelectedBranchId, isLoading, error, refreshContext } =
    useOfficerWorkspace();

  if (isLoading) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="py-16 flex flex-col items-center justify-center text-center"
      >
        <Loader2 className="w-7 h-7 text-teal-600 animate-spin mb-2" />
        <p className="text-sm font-medium text-slate-700">
          Verifying Needs Officer permissions...
        </p>
      </div>
    );
  }

  if (error || !context) {
    return (
      <div className="max-w-lg mx-auto mt-10 bg-white rounded-xl border border-rose-200 p-6 shadow-sm space-y-3">
        <div className="flex items-center gap-2 text-rose-700">
          <AlertCircle className="w-5 h-5" />
          <h2 className="text-sm font-bold">Unable to load Needs Officer Workspace</h2>
        </div>
        <p className="text-xs text-slate-600">
          {error || 'Could not confirm your authorization context.'}
        </p>
        <button
          type="button"
          onClick={() => refreshContext()}
          className="px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800"
        >
          Retry
        </button>
      </div>
    );
  }

  const isApprovalRoute =
    pathname === '/officer/approvals' || pathname.startsWith('/officer/approvals/');
  const isProfileRoute = pathname === '/officer/profile';
  const permitted =
    context.can_access_workspace ||
    (isApprovalRoute && context.can_access_approval_queue) ||
    (isProfileRoute && context.can_access_approval_queue);

  if (!permitted) {
    return (
      <div
        data-testid="officer-access-denied"
        className="max-w-lg mx-auto mt-10 bg-white rounded-xl border border-amber-200 p-6 shadow-sm space-y-3"
      >
        <div className="flex items-center gap-2 text-amber-800">
          <ShieldAlert className="w-5 h-5 shrink-0" />
          <h1 className="text-base font-bold text-slate-900">
            Restricted Needs Officer Workspace
          </h1>
        </div>
        <p className="text-xs text-slate-600 leading-relaxed">
          Your current account does not hold the <strong>Needs Officer</strong> permission required
          for this workspace section. NGO Administrators can grant Needs Officer access via Staff
          Invitations or Membership Request approvals.
        </p>
        <div className="pt-2 flex flex-wrap gap-2">
          <Link
            href="/overview"
            className="px-3.5 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
          >
            Return to NGO Overview
          </Link>
          {context.can_access_approval_queue && (
            <Link
              href="/officer/approvals"
              className="px-3.5 py-2 rounded-lg border border-slate-300 text-slate-700 text-xs font-semibold hover:bg-slate-50"
            >
              Open Approval Queue
            </Link>
          )}
        </div>
      </div>
    );
  }

  const showBranchSelector = context.accessible_branches.length > 1;

  return (
    <div className="space-y-5 max-w-[1440px] mx-auto">
      {showBranchSelector && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-xl px-4 py-2.5 shadow-xs">
          <div className="flex items-center gap-2 text-xs text-slate-600">
            <GitFork className="w-4 h-4 text-teal-600 shrink-0" />
            <span className="font-semibold text-slate-800">Branch Scope:</span>
            <span>
              {context.is_org_wide_scope ? 'Organization-wide access' : 'Multi-branch scope'}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <label htmlFor="officer-branch-selector" className="sr-only">
              Filter workspace by branch
            </label>
            <select
              id="officer-branch-selector"
              data-testid="officer-branch-selector"
              value={selectedBranchId}
              onChange={(e) => setSelectedBranchId(e.target.value)}
              className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 bg-white text-slate-800 font-medium focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">
                All Authorized Branches ({context.accessible_branches.length})
              </option>
              {context.accessible_branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name} {b.is_headquarters ? '(HQ)' : ''} — {b.city}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}
      {context.can_access_workspace && <OfficerWorkflowBar />}
      {children}
    </div>
  );
}

export default function OfficerWorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <OfficerWorkspaceProvider>
      <OfficerWorkspaceGate>{children}</OfficerWorkspaceGate>
    </OfficerWorkspaceProvider>
  );
}
