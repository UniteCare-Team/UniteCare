'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, ArrowLeft, Layers, Loader2, Sparkles } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type FieldSubmissionDetail,
  type SimilarityDecisionState,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import { NeedInvestigationWorkspace } from '@/components/officer/NeedInvestigationWorkspace';
import { WorkOrderPane } from '@/components/officer/WorkOrderPane';
import type { InvestigationTabKey } from '@/components/officer/WorkflowStepper';
import {
  CONFIDENCE_BAND_LABELS,
  CONFIDENCE_BAND_STYLES,
  MATCHING_STATUS_LABELS,
  MATCHING_STATUS_STYLES,
} from '@/components/officer/officer-utils';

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
  const [matchBusyId, setMatchBusyId] = useState<string | null>(null);
  const [matchError, setMatchError] = useState<string | null>(null);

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

  const handleMatchDecision = async (
    matchId: string,
    decision: SimilarityDecisionState
  ) => {
    setMatchBusyId(matchId);
    setMatchError(null);
    try {
      await apiClient.needsOfficer.decideSimilarityMatch(matchId, {
        decision,
        notes: 'Recorded by Needs Officer from Field Submission detail view.',
      });
      await loadDetail();
      await refreshCounts();
    } catch (err) {
      setMatchError(
        getSafeUserErrorMessage(err, 'Unable to record similarity match decision.')
      );
    } finally {
      setMatchBusyId(null);
    }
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
          href="/officer/groups"
          className="text-xs font-semibold text-teal-700 hover:underline"
        >
          Open Similarity Review &amp; Assessment Groups →
        </Link>
      </div>

      {/* Progressive Disclosure: Location Details & Related Reports */}
      {(submission.pin_code ||
        submission.ward_or_gp ||
        submission.landmark ||
        submission.beneficiary_family_info ||
        submission.additional_feedback ||
        submission.matching_status ||
        (submission.similarity_matches && submission.similarity_matches.length > 0)) && (
        <details
          open={Boolean(submission.similarity_matches && submission.similarity_matches.length > 0)}
          data-testid="submission-similarity-context"
          className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs text-xs"
        >
          <summary className="flex flex-wrap items-center justify-between gap-2 cursor-pointer select-none list-none">
            <div className="flex flex-wrap items-center gap-2">
              <Sparkles className="w-4 h-4 text-teal-600" />
              <span className="font-bold text-slate-900">
                Location Details &amp; Related Reports
                {submission.similarity_matches && submission.similarity_matches.length > 0
                  ? ` (${submission.similarity_matches.length})`
                  : ''}
              </span>
              {submission.matching_status && (
                <span
                  className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${MATCHING_STATUS_STYLES[submission.matching_status]}`}
                >
                  {MATCHING_STATUS_LABELS[submission.matching_status]}
                </span>
              )}
            </div>
            {submission.assessment_groups && submission.assessment_groups.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {submission.assessment_groups.map((grp) => (
                  <Link
                    key={grp.id}
                    href={`/officer/groups/${grp.id}`}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-teal-50 border border-teal-200 text-teal-800 text-[11px] font-semibold hover:bg-teal-100"
                  >
                    <Layers className="w-3 h-3" />
                    <span>{grp.title}</span>
                  </Link>
                ))}
              </div>
            )}
          </summary>

          <div className="space-y-3 pt-3 mt-3 border-t border-slate-100">

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 text-[11px] text-slate-700">
            {submission.pin_code && (
              <div className="bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-100">
                <span className="font-semibold text-slate-500">PIN Code: </span>
                <span className="font-semibold text-slate-900">{submission.pin_code}</span>
              </div>
            )}
            {submission.ward_or_gp && (
              <div className="bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-100">
                <span className="font-semibold text-slate-500">Ward / GP: </span>
                <span>{submission.ward_or_gp}</span>
              </div>
            )}
            {submission.landmark && (
              <div className="bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-100 sm:col-span-2">
                <span className="font-semibold text-slate-500">Landmark: </span>
                <span>{submission.landmark}</span>
              </div>
            )}
            {submission.beneficiary_family_info && (
              <div className="bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-100 sm:col-span-2">
                <span className="font-semibold text-slate-500">Beneficiary / Family Context: </span>
                <span>{submission.beneficiary_family_info}</span>
              </div>
            )}
            {submission.additional_feedback && (
              <div className="bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-100 sm:col-span-2">
                <span className="font-semibold text-slate-500">Additional Feedback: </span>
                <span>{submission.additional_feedback}</span>
              </div>
            )}
          </div>

          {matchError && (
            <p className="text-[11px] text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5">
              {matchError}
            </p>
          )}

          {submission.similarity_matches && submission.similarity_matches.length > 0 && (
            <div className="space-y-2 pt-1 border-t border-slate-100">
              <p className="text-[11px] font-semibold text-slate-600">
                Suggested Related Reports ({submission.similarity_matches.length})
              </p>
              <div className="space-y-2">
                {submission.similarity_matches.map((m) => (
                  <div
                    key={m.id}
                    className="rounded-lg border border-slate-200 p-3 flex flex-col md:flex-row md:items-center justify-between gap-2 bg-slate-50/60"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Link
                          href={`/officer/submissions/${m.other_submission_id}`}
                          className="font-bold text-slate-900 hover:text-teal-700"
                        >
                          {m.other_submission_title}
                        </Link>
                        <span
                          className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${CONFIDENCE_BAND_STYLES[m.confidence_band]}`}
                        >
                          {CONFIDENCE_BAND_LABELS[m.confidence_band]}
                        </span>
                        <span
                          data-testid={`match-eligibility-badge-${m.id}`}
                          className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${
                            m.match_eligibility_state === 'human_confirmed'
                              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                              : m.is_ai_supported_match && !m.ai_verification_stale
                                ? 'bg-teal-50 border-teal-200 text-teal-900'
                                : m.match_eligibility_state === 'verification_conflicting' ||
                                    m.match_eligibility_state === 'verification_unsupported' ||
                                    m.ai_verification_stale
                                  ? 'bg-amber-50 border-amber-200 text-amber-900'
                                  : 'bg-slate-100 border-slate-200 text-slate-700'
                          }`}
                        >
                          {m.presentation_label || 'Unverified Candidate (Deterministic)'}
                        </span>
                        <span className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-medium text-slate-600">
                          {m.decision_state.replace(/_/g, ' ')}
                        </span>
                      </div>
                      {m.explanations.length > 0 && (
                        <p className="text-[11px] text-slate-600">
                          {m.explanations.join(' • ')}
                        </p>
                      )}
                      {m.conflicts.length > 0 && (
                        <p className="text-[11px] text-amber-800">
                          Differences: {m.conflicts.join(' • ')}
                        </p>
                      )}
                      {m.ai_verification_explanation && !m.ai_verification_stale && (
                        <div className="rounded border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] text-slate-700 space-y-0.5">
                          <p>
                            <span className="font-semibold text-slate-800">
                              AI Context Check:
                            </span>{' '}
                            {m.ai_verification_explanation}
                          </p>
                          {m.ai_supporting_factors && m.ai_supporting_factors.length > 0 && (
                            <p className="text-teal-800">
                              Supporting: {m.ai_supporting_factors.join(' • ')}
                            </p>
                          )}
                          {m.ai_conflicting_signals && m.ai_conflicting_signals.length > 0 && (
                            <p className="text-amber-800">
                              Context conflicts: {m.ai_conflicting_signals.join(' • ')}
                            </p>
                          )}
                          {m.ai_limitations && m.ai_limitations.length > 0 && (
                            <p className="text-slate-500">
                              Limitations: {m.ai_limitations.join(' • ')}
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                    {m.decision_state === 'suggested' && (
                      <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          disabled={matchBusyId === m.id}
                          onClick={() => handleMatchDecision(m.id, 'confirmed_same_need')}
                          className="px-2.5 py-1 rounded border border-teal-300 bg-teal-50 hover:bg-teal-100 text-teal-900 text-[11px] font-semibold disabled:opacity-50"
                        >
                          Same Need
                        </button>
                        <button
                          type="button"
                          disabled={matchBusyId === m.id}
                          onClick={() => handleMatchDecision(m.id, 'related_but_separate')}
                          className="px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-[11px] font-semibold disabled:opacity-50"
                        >
                          Keep Separate
                        </button>
                        <button
                          type="button"
                          disabled={matchBusyId === m.id}
                          onClick={() => handleMatchDecision(m.id, 'confirmed_duplicate')}
                          className="px-2.5 py-1 rounded border border-purple-200 bg-purple-50 hover:bg-purple-100 text-purple-900 text-[11px] font-semibold disabled:opacity-50"
                        >
                          Duplicate
                        </button>
                        <button
                          type="button"
                          disabled={matchBusyId === m.id}
                          onClick={() => handleMatchDecision(m.id, 'rejected')}
                          className="px-2.5 py-1 rounded border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-[11px] font-semibold disabled:opacity-50"
                        >
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
          </div>
        </details>
      )}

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
