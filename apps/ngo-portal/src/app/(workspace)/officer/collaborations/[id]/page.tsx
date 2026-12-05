'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowUpRight,
  CheckCircle2,
  Globe,
  Loader2,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type OfficerCollaborationRequestDetail,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  COLLAB_REQ_STATUS_LABELS,
  COLLAB_REQ_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatActionLabel,
  formatOfficerDateTime,
} from '@/components/officer/officer-utils';

export default function OfficerCollaborationRequestDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [detail, setDetail] = useState<OfficerCollaborationRequestDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [issueOpen, setIssueOpen] = useState(false);
  const [issueReason, setIssueReason] = useState('');
  const [declineTargetId, setDeclineTargetId] = useState<string | null>(null);
  const [declineReason, setDeclineReason] = useState('');

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.needsOfficer.getCollaborationRequest(id);
      setDetail(data);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Collaboration Request details.'));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handlePublish = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.publishCollaborationRequest(id);
      setDetail(updated);
      setFeedback('Published to Need Pool for partner NGO discovery.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to publish Collaboration Request.'));
    } finally {
      setBusy(false);
    }
  };

  const handleApproveResponse = async (collaborationId: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.reviewCollaborationResponse(
        id,
        collaborationId,
        { decision: 'approve' }
      );
      setDetail(updated);
      setFeedback('Partner NGO response accepted.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not accept partner response.'));
    } finally {
      setBusy(false);
    }
  };

  const handleDeclineResponse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!declineTargetId) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.reviewCollaborationResponse(
        id,
        declineTargetId,
        { decision: 'decline', decision_reason: declineReason.trim() }
      );
      setDetail(updated);
      setDeclineTargetId(null);
      setDeclineReason('');
      setFeedback('Partner NGO response declined.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not decline partner response.'));
    } finally {
      setBusy(false);
    }
  };

  const handleComplete = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.completeCollaborationRequest(id, {});
      setDetail(updated);
      setFeedback('Collaboration Request marked completed.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not mark request completed.'));
    } finally {
      setBusy(false);
    }
  };

  const handleRaiseIssue = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.needsOfficer.raiseCollaborationIssue(id, {
        reason: issueReason.trim(),
      });
      setDetail(updated);
      setIssueOpen(false);
      setIssueReason('');
      setFeedback('Issue recorded in Collaboration Request audit history.');
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Could not record issue.'));
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading collaboration request...</span>
      </div>
    );
  }

  if (error && !detail) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-2 text-xs">
        <p className="font-bold text-rose-700">{error}</p>
        <Link href="/officer/collaborations" className="text-teal-700 font-semibold underline">
          Back to Collaboration Requests
        </Link>
      </div>
    );
  }

  if (!detail) return null;

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div className="space-y-1">
          <Link
            href="/officer/collaborations"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Collaboration Requests
          </Link>
          <h1 className="text-xl font-bold text-slate-900">{detail.title}</h1>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`px-2 py-0.5 rounded-full border font-semibold ${COLLAB_REQ_STATUS_STYLES[detail.status]}`}
            >
              {COLLAB_REQ_STATUS_LABELS[detail.status]}
            </span>
            <span
              className={`px-2 py-0.5 rounded-full border font-semibold ${URGENCY_STYLES[detail.urgency]}`}
            >
              {URGENCY_LABELS[detail.urgency]} Urgency
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {detail.status === 'draft' && (
            <button
              type="button"
              disabled={busy}
              onClick={handlePublish}
              data-testid="publish-collab-request-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <Globe className="w-3.5 h-3.5" /> Publish to Need Pool
            </button>
          )}
          {detail.status !== 'completed' && detail.status !== 'draft' && (
            <button
              type="button"
              disabled={busy}
              onClick={handleComplete}
              data-testid="complete-collab-request-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
            >
              <CheckCircle2 className="w-3.5 h-3.5" /> Mark Completed
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => setIssueOpen(true)}
            data-testid="raise-collab-issue-btn"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
          >
            <AlertTriangle className="w-3.5 h-3.5" /> Raise Issue
          </button>
        </div>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 space-y-5">
          {/* Request Summary */}
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs">
            <h2 className="text-sm font-bold text-slate-900">Assistance Requested</h2>
            <p className="text-slate-700 whitespace-pre-wrap">{detail.assistance_sought}</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-100">
              <div>
                <span className="text-slate-400 block">Original NGO Need</span>
                <Link
                  href={`/needs/${detail.source_need_id}`}
                  className="font-semibold text-teal-700 hover:underline inline-flex items-center gap-1"
                >
                  {detail.source_need_title} <ArrowUpRight className="w-3 h-3" />
                </Link>
              </div>
              <div>
                <span className="text-slate-400 block">Need Pool Entry</span>
                {detail.pool_need_id ? (
                  <Link
                    href={`/needs/${detail.pool_need_id}`}
                    className="font-semibold text-teal-700 hover:underline inline-flex items-center gap-1"
                  >
                    View in Need Pool <ArrowUpRight className="w-3 h-3" />
                  </Link>
                ) : (
                  <span className="text-slate-500">Not published yet</span>
                )}
              </div>
            </div>
            {detail.issue_notes && (
              <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-900">
                <p className="font-bold">Recorded Issue</p>
                <p className="mt-0.5">{detail.issue_notes}</p>
              </div>
            )}
          </section>

          {/* Partner NGO Responses */}
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs">
            <h2 className="text-sm font-bold text-slate-900">
              Partner NGO Responses ({detail.responses.length})
            </h2>
            {detail.responses.length === 0 ? (
              <p className="text-slate-500">
                {detail.pool_need_id
                  ? 'No partner NGOs have responded to this request in the Need Pool yet.'
                  : 'Publish this request to the Need Pool so partner NGOs can discover and respond.'}
              </p>
            ) : (
              <div className="divide-y divide-slate-100">
                {detail.responses.map((resp) => (
                  <div
                    key={resp.id}
                    className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div className="space-y-1">
                      <p className="font-bold text-slate-900">
                        {resp.organization_name || resp.organization_id}
                      </p>
                      <p className="text-slate-600">{resp.proposed_contribution}</p>
                      <p className="text-[11px] text-slate-500 capitalize">
                        Status: <strong>{resp.status.replace(/_/g, ' ')}</strong>
                        {resp.progress_percent != null
                          ? ` • Progress: ${resp.progress_percent}%`
                          : ''}
                        {resp.progress_notes ? ` • ${resp.progress_notes}` : ''}
                      </p>
                    </div>
                    {resp.status === 'requested' && (
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleApproveResponse(resp.id)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Accept
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => {
                            setDeclineTargetId(resp.id);
                            setDeclineReason('');
                          }}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-300 bg-rose-50 text-rose-800 font-semibold"
                        >
                          <XCircle className="w-3.5 h-3.5" /> Decline
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Audit History */}
        <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-3 text-xs h-fit">
          <h2 className="text-sm font-bold text-slate-900">Audit History</h2>
          {detail.audit_history.length === 0 ? (
            <p className="text-slate-500">No events recorded yet.</p>
          ) : (
            <ul className="space-y-2.5">
              {detail.audit_history.map((ev) => (
                <li key={ev.id} className="border-l-2 border-teal-500 pl-3 py-0.5">
                  <p className="font-semibold text-slate-800">{formatActionLabel(ev.action)}</p>
                  {ev.reason && <p className="text-[11px] text-slate-600">{ev.reason}</p>}
                  <p className="text-[10px] text-slate-400">
                    {ev.actor_name} • {formatOfficerDateTime(ev.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Decline Response Modal */}
      {declineTargetId && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Decline Partner Response</h2>
              <button
                type="button"
                onClick={() => setDeclineTargetId(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleDeclineResponse} className="p-5 space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Reason *</label>
                <textarea
                  required
                  minLength={3}
                  rows={3}
                  value={declineReason}
                  onChange={(e) => setDeclineReason(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setDeclineTargetId(null)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-rose-600 text-white font-semibold"
                >
                  Decline Response
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Raise Issue Modal */}
      {issueOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Raise Collaboration Issue</h2>
              <button
                type="button"
                onClick={() => setIssueOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleRaiseIssue} className="p-5 space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Issue Description *
                </label>
                <textarea
                  required
                  minLength={5}
                  rows={3}
                  value={issueReason}
                  onChange={(e) => setIssueReason(e.target.value)}
                  placeholder="Describe the coordination issue for audit and follow-up..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIssueOpen(false)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-2 rounded-lg bg-rose-600 text-white font-semibold"
                >
                  Record Issue
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
