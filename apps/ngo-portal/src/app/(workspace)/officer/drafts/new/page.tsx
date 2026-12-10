'use client';

import React, { Suspense, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowLeft, Loader2 } from 'lucide-react';
import type { SourceSubmissionSummary } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { NeedDraftEditor } from '@/components/officer/NeedDraftEditor';

function NewNeedDraftContent() {
  const searchParams = useSearchParams();
  const groupId = searchParams?.get('groupId') || null;
  const singleSubId = searchParams?.get('submissionId') || null;
  const multiSubIdsRaw = searchParams?.get('submissionIds') || '';
  const focusAiIntake = searchParams?.get('intake') === 'ai';

  const submissionIds = multiSubIdsRaw
    ? multiSubIdsRaw.split(',').filter(Boolean)
    : singleSubId
      ? [singleSubId]
      : [];

  const [loadingSource, setLoadingSource] = useState(
    Boolean(groupId || submissionIds.length > 0)
  );
  const [sourceSummaries, setSourceSummaries] = useState<SourceSubmissionSummary[]>([]);

  useEffect(() => {
    let active = true;
    const loadSources = async () => {
      if (!groupId && submissionIds.length === 0) {
        setLoadingSource(false);
        return;
      }
      try {
        if (groupId) {
          const grp = await apiClient.needsOfficer.getGroup(groupId);
          if (!active) return;
          const allowedSet = submissionIds.length > 0 ? new Set(submissionIds) : null;
          setSourceSummaries(
            grp.submissions
              .filter((m) => (allowedSet ? allowedSet.has(m.submission.id) : true))
              .map((m) => ({
                id: m.submission.id,
                title: m.submission.title,
                submitter_name: m.submission.submitter_name,
                submitter_role: m.submission.submitter_role,
                locality: m.submission.locality,
                city: m.submission.city,
                urgency: m.submission.urgency,
                status: m.submission.status,
                link_type: 'source_evidence',
                affected_people_count: m.submission.affected_people_count,
                affected_families_count: m.submission.affected_families_count,
                attachment_count: m.submission.attachment_count,
                submitted_at: m.submission.submitted_at,
              }))
          );
        } else if (singleSubId) {
          const sub = await apiClient.needsOfficer.getSubmission(singleSubId);
          if (!active) return;
          setSourceSummaries([
            {
              id: sub.id,
              title: sub.title,
              submitter_name: sub.submitter_name,
              submitter_role: sub.submitter_role,
              locality: sub.locality,
              city: sub.city,
              urgency: sub.urgency,
              status: sub.status,
              link_type: 'source_evidence',
              affected_people_count: sub.affected_people_count,
              affected_families_count: sub.affected_families_count,
              attachment_count: sub.attachment_count,
              submitted_at: sub.submitted_at,
            },
          ]);
        }
      } catch {
        // Proceed cleanly without blocking draft creation
      } finally {
        if (active) setLoadingSource(false);
      }
    };
    loadSources();
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groupId, singleSubId, multiSubIdsRaw]);

  return (
    <div className="space-y-5">
      <div>
        <Link
          href="/officer/drafts"
          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Need Drafts
        </Link>
        <h1 className="text-xl font-bold text-slate-900 mt-1">Prepare Formal Community Need</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          All officer-entered values remain in your NGO&apos;s internal approval pathway until
          approved.
        </p>
      </div>

      {loadingSource ? (
        <div className="py-12 flex flex-col items-center justify-center text-slate-500">
          <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
          <span className="text-xs">Loading linked source evidence...</span>
        </div>
      ) : (
        <NeedDraftEditor
          mode="create"
          initialGroupId={groupId}
          initialSubmissionIds={submissionIds}
          initialSourceSubmissions={sourceSummaries}
          focusAiIntake={focusAiIntake}
        />
      )}
    </div>
  );
}

export default function NewNeedDraftPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
        </div>
      }
    >
      <NewNeedDraftContent />
    </Suspense>
  );
}
