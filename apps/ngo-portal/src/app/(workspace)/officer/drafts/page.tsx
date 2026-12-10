'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, FileEdit, Loader2, Plus, Sparkles } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedDraftListItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  MISSING_FIELD_LABELS,
  URGENCY_LABELS,
  URGENCY_STYLES,
  WORKFLOW_STATUS_LABELS,
  WORKFLOW_STATUS_STYLES,
  formatOfficerDateTime,
} from '@/components/officer/officer-utils';

export default function OfficerNeedDraftsPage() {
  const { selectedBranchId } = useOfficerWorkspace();
  const [drafts, setDrafts] = useState<NeedDraftListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDrafts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listDrafts({
        branch_id: selectedBranchId || undefined,
        limit: 50,
      });
      setDrafts(res.items);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Need Drafts.'));
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId]);

  useEffect(() => {
    loadDrafts();
  }, [loadDrafts]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Need Drafts</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Prepare formal Community Needs from verified Field Submissions or Assessment Groups
            before submitting for approval.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 self-start">
          <Link
            href="/officer/drafts/new?intake=ai"
            data-testid="ai-need-intake-cta"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-teal-600 bg-teal-50 hover:bg-teal-100 text-teal-900 text-xs font-semibold"
          >
            <Sparkles className="w-3.5 h-3.5 text-teal-700" />
            <span>AI-Assisted Need Intake</span>
          </Link>
          <Link
            href="/officer/drafts/new"
            data-testid="new-need-draft-btn"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Need Draft</span>
          </Link>
        </div>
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
            <span className="text-xs">Loading Need Drafts...</span>
          </div>
        ) : drafts.length === 0 ? (
          <div data-testid="drafts-empty-state" className="p-10 text-center space-y-2">
            <FileEdit className="w-7 h-7 text-slate-300 mx-auto" />
            <p className="text-sm font-semibold text-slate-800">No Need Drafts in progress</p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Start a Need Draft from a reviewed Field Submission, an Assessment Group, or click
              &ldquo;New Need Draft&rdquo;.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                  <th className="py-2.5 px-4">Draft Title</th>
                  <th className="py-2.5 px-3">Source Evidence</th>
                  <th className="py-2.5 px-3">Created By</th>
                  <th className="py-2.5 px-3">Last Updated</th>
                  <th className="py-2.5 px-3">Missing Fields</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {drafts.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4">
                      <Link
                        href={`/officer/drafts/${d.id}`}
                        className="font-semibold text-slate-900 hover:text-teal-700"
                      >
                        {d.title}
                      </Link>
                      <div className="mt-0.5 flex items-center gap-1.5">
                        <span
                          className={`px-1.5 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[d.urgency]}`}
                        >
                          {URGENCY_LABELS[d.urgency]}
                        </span>
                        {d.branch_name && (
                          <span className="text-[11px] text-slate-500">{d.branch_name}</span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-slate-600">
                      {d.assessment_group_title && (
                        <p className="font-medium text-slate-800">{d.assessment_group_title}</p>
                      )}
                      <p className="text-[11px] text-slate-500">
                        {d.source_submissions_count} source submission
                        {d.source_submissions_count === 1 ? '' : 's'}
                      </p>
                    </td>
                    <td className="py-3 px-3 text-slate-700">{d.created_by_name}</td>
                    <td className="py-3 px-3 text-slate-600 whitespace-nowrap">
                      {formatOfficerDateTime(d.updated_at)}
                    </td>
                    <td className="py-3 px-3">
                      {d.missing_required_fields.length === 0 ? (
                        <span className="text-emerald-700 font-semibold">Ready</span>
                      ) : (
                        <span className="text-amber-800 font-medium">
                          {d.missing_required_fields
                            .slice(0, 2)
                            .map((f) => MISSING_FIELD_LABELS[f] || f)
                            .join(', ')}
                          {d.missing_required_fields.length > 2
                            ? ` +${d.missing_required_fields.length - 2}`
                            : ''}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-semibold ${WORKFLOW_STATUS_STYLES[d.workflow_status]}`}
                      >
                        {WORKFLOW_STATUS_LABELS[d.workflow_status]}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-right whitespace-nowrap">
                      <Link
                        href={`/officer/drafts/${d.id}`}
                        className="text-teal-700 hover:underline font-semibold"
                      >
                        Continue Editing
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
