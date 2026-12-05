'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  Handshake,
  Loader2,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovedNeedListItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  COLLAB_REQ_STATUS_LABELS,
  COLLAB_REQ_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatOfficerDate,
} from '@/components/officer/officer-utils';

export default function OfficerApprovedNeedsPage() {
  const { selectedBranchId } = useOfficerWorkspace();
  const [items, setItems] = useState<ApprovedNeedListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadApproved = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listApproved({
        branch_id: selectedBranchId || undefined,
        limit: 50,
      });
      setItems(res.items);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Approved Needs.'));
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId]);

  useEffect(() => {
    loadApproved();
  }, [loadApproved]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Approved Needs</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Compact overview of approved internal Needs handed off to{' '}
            <Link href="/needs/active" className="text-teal-700 font-semibold hover:underline">
              My Active Needs
            </Link>
            , which remains the operational source of truth.
          </p>
        </div>
        <Link
          href="/needs/active"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold self-start"
        >
          <ClipboardCheck className="w-3.5 h-3.5 text-teal-600" />
          <span>Open My Active Needs</span>
        </Link>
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
            <span className="text-xs">Loading approved needs...</span>
          </div>
        ) : items.length === 0 ? (
          <div data-testid="approved-empty-state" className="p-10 text-center space-y-2">
            <CheckCircle2 className="w-7 h-7 text-slate-300 mx-auto" />
            <p className="text-sm font-semibold text-slate-800">No approved Needs yet</p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Once a formal Community Need completes approval in the Approval Queue, it is handed
              off into My Active Needs and listed here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                  <th className="py-2.5 px-4">Need Title</th>
                  <th className="py-2.5 px-3">Approved</th>
                  <th className="py-2.5 px-3">NGO Operational Status</th>
                  <th className="py-2.5 px-3">Collaboration Request</th>
                  <th className="py-2.5 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {items.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4">
                      <Link
                        href={item.need_detail_route}
                        className="font-semibold text-slate-900 hover:text-teal-700"
                      >
                        {item.title}
                      </Link>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span
                          className={`px-1.5 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[item.urgency]}`}
                        >
                          {URGENCY_LABELS[item.urgency]}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {item.branch_name || 'HQ'} • {item.city}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <p className="font-medium text-slate-800">
                        {formatOfficerDate(item.approved_at)}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        By {item.approved_by_name || 'Authorized Approver'}
                      </p>
                    </td>
                    <td className="py-3 px-3">
                      <p className="font-semibold text-slate-800 capitalize">
                        {item.operational_need_status.replace(/_/g, ' ')}
                      </p>
                      {item.my_active_contribution_status && (
                        <p className="text-[11px] text-teal-700 capitalize">
                          Active workflow: {item.my_active_contribution_status.replace(/_/g, ' ')}
                          {item.my_active_progress_percent != null
                            ? ` (${item.my_active_progress_percent}%)`
                            : ''}
                        </p>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      {item.linked_collaboration_request ? (
                        <Link
                          href={`/officer/collaborations/${item.linked_collaboration_request.id}`}
                          className="inline-flex flex-col gap-0.5 hover:underline"
                        >
                          <span className="font-medium text-teal-700">
                            {item.linked_collaboration_request.title}
                          </span>
                          <span
                            className={`inline-flex self-start px-2 py-0.5 rounded-full border text-[10px] font-semibold ${COLLAB_REQ_STATUS_STYLES[item.linked_collaboration_request.status]}`}
                          >
                            {COLLAB_REQ_STATUS_LABELS[item.linked_collaboration_request.status]}
                          </span>
                        </Link>
                      ) : (
                        <span className="text-slate-400">None (NGO-internal only)</span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right whitespace-nowrap space-x-2">
                      <Link
                        href={item.need_detail_route}
                        className="inline-flex items-center gap-1 text-teal-700 font-semibold hover:underline"
                      >
                        Need Detail <ArrowUpRight className="w-3 h-3" />
                      </Link>
                      <Link
                        href={`/officer/collaborations?createForNeed=${item.id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 font-semibold"
                      >
                        <Handshake className="w-3 h-3 text-teal-600" />
                        Request Help
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
