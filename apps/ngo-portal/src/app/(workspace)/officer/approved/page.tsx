'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  Archive,
  ArrowUpRight,
  CheckCircle2,
  ClipboardCheck,
  Loader2,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovedNeedListItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatOfficerDate,
} from '@/components/officer/officer-utils';

type ApprovedFilterTab = 'all' | 'active' | 'archived';

const ARCHIVED_STATUSES = new Set(['fulfilled', 'closed', 'cancelled']);

export default function OfficerApprovedNeedsPage() {
  const { selectedBranchId } = useOfficerWorkspace();
  const [items, setItems] = useState<ApprovedNeedListItem[]>([]);
  const [filterTab, setFilterTab] = useState<ApprovedFilterTab>('all');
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

  const filteredItems = useMemo(() => {
    if (filterTab === 'active') {
      return items.filter(
        (item) => !ARCHIVED_STATUSES.has(item.operational_need_status.toLowerCase())
      );
    }
    if (filterTab === 'archived') {
      return items.filter((item) =>
        ARCHIVED_STATUSES.has(item.operational_need_status.toLowerCase())
      );
    }
    return items;
  }, [items, filterTab]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Approved Needs / Archive</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Track officer-approved Needs handed off to{' '}
            <Link href="/needs/active" className="text-teal-700 font-semibold hover:underline">
              NGO Active Needs
            </Link>{' '}
            and completed or closed records in the archive.
          </p>
        </div>
        <Link
          href="/needs/active"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold self-start"
        >
          <ClipboardCheck className="w-3.5 h-3.5 text-teal-600" />
          <span>Open NGO Active Needs</span>
        </Link>
      </div>

      {/* Active vs Archive Filter Tabs */}
      <div
        role="tablist"
        aria-label="Approved and archived needs filter"
        className="flex items-center gap-2 border-b border-slate-200 pb-2"
      >
        {(
          [
            { key: 'all', label: `All Records (${items.length})` },
            {
              key: 'active',
              label: `Active in NGO (${items.filter((i) => !ARCHIVED_STATUSES.has(i.operational_need_status.toLowerCase())).length})`,
            },
            {
              key: 'archived',
              label: `Archived / Completed (${items.filter((i) => ARCHIVED_STATUSES.has(i.operational_need_status.toLowerCase())).length})`,
            },
          ] as { key: ApprovedFilterTab; label: string }[]
        ).map((tab) => {
          const active = filterTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={active}
              data-testid={`approved-tab-${tab.key}`}
              onClick={() => setFilterTab(tab.key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                active
                  ? 'bg-teal-700 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              {tab.label}
            </button>
          );
        })}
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
        ) : filteredItems.length === 0 ? (
          <div data-testid="approved-empty-state" className="p-10 text-center space-y-2">
            {filterTab === 'archived' ? (
              <Archive className="w-7 h-7 text-slate-300 mx-auto" />
            ) : (
              <CheckCircle2 className="w-7 h-7 text-slate-300 mx-auto" />
            )}
            <p className="text-sm font-semibold text-slate-800">
              {filterTab === 'archived'
                ? 'No archived Needs yet'
                : filterTab === 'active'
                  ? 'No currently active approved Needs'
                  : 'No approved Needs yet'}
            </p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Once a formal Community Need completes approval in the Approval Queue, it is handed
              off into NGO Active Needs and tracked here through completion and archive.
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
                  <th className="py-2.5 px-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {filteredItems.map((item) => {
                  const isArchived = ARCHIVED_STATUSES.has(
                    item.operational_need_status.toLowerCase()
                  );
                  return (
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
                        <span
                          className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-semibold capitalize ${
                            isArchived
                              ? 'bg-slate-100 text-slate-700 border-slate-300'
                              : 'bg-emerald-50 text-emerald-800 border-emerald-200'
                          }`}
                        >
                          {isArchived ? 'Archived • ' : 'Active • '}
                          {item.operational_need_status.replace(/_/g, ' ')}
                        </span>
                        {item.my_active_contribution_status && (
                          <p className="text-[11px] text-teal-700 capitalize mt-0.5">
                            Progress: {item.my_active_contribution_status.replace(/_/g, ' ')}
                            {item.my_active_progress_percent != null
                              ? ` (${item.my_active_progress_percent}%)`
                              : ''}
                          </p>
                        )}
                      </td>
                      <td className="py-3 px-3 text-right whitespace-nowrap">
                        <Link
                          href={item.need_detail_route}
                          className="inline-flex items-center gap-1 text-teal-700 font-semibold hover:underline"
                        >
                          {isArchived ? 'View Archive Record' : 'Open Active Need'}{' '}
                          <ArrowUpRight className="w-3 h-3" />
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
