'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, CheckSquare, Loader2, ShieldCheck } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovalQueueItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  URGENCY_LABELS,
  URGENCY_STYLES,
  WORKFLOW_STATUS_LABELS,
  WORKFLOW_STATUS_STYLES,
  formatOfficerDateTime,
} from '@/components/officer/officer-utils';

export default function OfficerApprovalQueuePage() {
  const { selectedBranchId } = useOfficerWorkspace();
  const [items, setItems] = useState<ApprovalQueueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listApprovals({
        branch_id: selectedBranchId || undefined,
        limit: 50,
      });
      setItems(res.items);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load the Approval Queue.'));
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Approval Queue</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Formal Community Needs awaiting authorization under your NGO&apos;s approval policy before
          entering My Active Needs.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-10 flex flex-col items-center justify-center text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
            <span className="text-xs">Loading pending approvals...</span>
          </div>
        ) : items.length === 0 ? (
          <div data-testid="approvals-empty-state" className="p-10 text-center space-y-2">
            <CheckSquare className="w-7 h-7 text-slate-300 mx-auto" />
            <p className="text-sm font-semibold text-slate-800">
              No Needs currently awaiting approval
            </p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Formal Need Drafts submitted for authorization within your scope will appear here.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {items.map((item) => (
              <div
                key={item.id}
                data-testid={`approval-row-${item.id}`}
                className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50/70 transition-colors"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[item.urgency]}`}
                    >
                      {URGENCY_LABELS[item.urgency]}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${
                        item.is_sensitive_or_high_impact
                          ? 'bg-amber-50 border-amber-300 text-amber-900'
                          : 'bg-slate-100 border-slate-200 text-slate-700'
                      }`}
                    >
                      {item.is_sensitive_or_high_impact ? 'Sensitive' : 'Standard'}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${WORKFLOW_STATUS_STYLES[item.workflow_status]}`}
                    >
                      {WORKFLOW_STATUS_LABELS[item.workflow_status]}
                    </span>
                    <span className="text-[11px] font-semibold text-slate-600">
                      Approvals: {item.completed_approvals_count} / {item.required_approvals_count}
                    </span>
                  </div>
                  <Link
                    href={`/officer/approvals/${item.id}`}
                    className="text-sm font-bold text-slate-900 hover:text-teal-700 block truncate"
                  >
                    {item.title}
                  </Link>
                  <p className="text-[11px] text-slate-500">
                    {item.branch_name || 'Organization HQ'} • {item.city}, {item.state_province} •
                    Submitted {formatOfficerDateTime(item.submitted_for_approval_at)} •{' '}
                    {item.source_submissions_count} source submission(s)
                  </p>
                  <p className="text-[11px] text-slate-600 flex items-center gap-1">
                    <ShieldCheck className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                    <span>{item.policy_label}</span>
                  </p>
                  {!item.can_caller_approve_now && item.cannot_approve_reason && (
                    <p className="text-[11px] text-amber-800 font-medium">
                      {item.cannot_approve_reason}
                    </p>
                  )}
                </div>
                <Link
                  href={`/officer/approvals/${item.id}`}
                  className="px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shrink-0 self-start sm:self-center"
                >
                  Review Decision
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
