'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, ArrowLeft, Loader2 } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type FieldSubmissionDetail,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import { NeedInvestigationWorkspace } from '@/components/officer/NeedInvestigationWorkspace';
import { WorkOrderPane } from '@/components/officer/WorkOrderPane';
import type { InvestigationTabKey } from '@/components/officer/WorkflowStepper';

export default function OfficerSubmissionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { refreshCounts } = useOfficerWorkspace();

  const [submission, setSubmission] = useState<FieldSubmissionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<InvestigationTabKey>('overview');

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.needsOfficer.getSubmission(id);
      setSubmission(data);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load this field submission or you do not have access to it.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleUpdated = async (updated: FieldSubmissionDetail) => {
    setSubmission(updated);
    await refreshCounts();
  };

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading submission details...</span>
      </div>
    );
  }

  if (error || !submission) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-3">
        <div className="flex items-center gap-2 text-rose-700 font-bold text-sm">
          <AlertCircle className="w-4 h-4" />
          <span>Unable to view Field Submission</span>
        </div>
        <p className="text-xs text-slate-600">{error}</p>
        <Link
          href="/officer/submissions"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Field Submissions
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href="/officer/submissions"
          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Field Submissions
        </Link>
        <Link
          href="/officer/overview"
          className="text-xs font-semibold text-teal-700 hover:underline"
        >
          Open Full Three-Pane Command Workspace
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-8">
          <NeedInvestigationWorkspace
            submission={submission}
            activeTab={activeTab}
            onTabChange={setActiveTab}
            onUpdated={handleUpdated}
          />
        </div>
        <div className="lg:col-span-4">
          <WorkOrderPane
            submission={submission}
            onUpdated={handleUpdated}
            onJumpToTab={setActiveTab}
          />
        </div>
      </div>
    </div>
  );
}
