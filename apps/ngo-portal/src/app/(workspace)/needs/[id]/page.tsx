'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import {
  ArrowLeft,
  MapPin,
  Calendar,
  Package,
  Users,
  ShieldCheck,
  HeartHandshake,
  ClipboardCheck,
  AlertCircle,
  Loader2,
  CheckCircle2,
  XCircle,
  RefreshCw,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedCollaborationDTO,
  type NeedDetailResponse,
} from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  formatCategoryLabel,
  formatCollaborationStatusLabel,
  formatNeedDate,
  formatNeedLocation,
  formatNeedStatusLabel,
  formatUrgencyLabel,
  getCollaborationStatusStyle,
  getNeedStatusStyle,
  getUrgencyStyle,
} from '@/components/needs/needs-utils';

export default function NeedDetailPage() {
  const params = useParams();
  const needId = typeof params?.id === 'string' ? params.id : '';
  const { refreshDashboard } = useAuth();

  const [detail, setDetail] = useState<NeedDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [proposedContribution, setProposedContribution] = useState('');
  const [submittingRequest, setSubmittingRequest] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Incoming collaboration review state (only shown if detail.can_review_collaborations)
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [declineTargetId, setDeclineTargetId] = useState<string | null>(null);
  const [declineReason, setDeclineReason] = useState('');

  const loadDetail = useCallback(async () => {
    if (!needId) {
      setLoading(false);
      setError('Invalid need identifier.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.needs.get(needId);
      setDetail(data);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load community need details right now.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [needId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleRequestCollaboration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) return;
    if (proposedContribution.trim().length < 5) {
      setActionError('Please describe your NGO’s proposed contribution (at least 5 characters).');
      return;
    }
    setSubmittingRequest(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.requestCollaboration(detail.id, {
        proposed_contribution: proposedContribution.trim(),
      });
      setProposedContribution('');
      setFeedback(
        'Collaboration request submitted with status "Requested (Pending Approval)".'
      );
      await loadDetail();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to submit collaboration request.')
      );
    } finally {
      setSubmittingRequest(false);
    }
  };

  const handleWithdraw = async () => {
    if (!detail?.my_collaboration) return;
    setSubmittingRequest(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.updateCollaboration(detail.id, detail.my_collaboration.id, {
        status: 'withdrawn',
      });
      setFeedback('Pending collaboration request withdrawn.');
      await loadDetail();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to withdraw collaboration request.')
      );
    } finally {
      setSubmittingRequest(false);
    }
  };

  const handleApproveRequest = async (collab: NeedCollaborationDTO) => {
    if (!detail) return;
    setReviewingId(collab.id);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.reviewCollaboration(detail.id, collab.id, {
        decision: 'approve',
        decision_reason: 'Approved for multi-NGO collaboration.',
      });
      setFeedback(
        `Approved collaboration request from ${collab.organization_name || 'partner NGO'}.`
      );
      await loadDetail();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to approve collaboration request.')
      );
    } finally {
      setReviewingId(null);
    }
  };

  const handleDeclineRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !declineTargetId) return;
    if (declineReason.trim().length < 3) {
      setActionError('Please enter a brief reason (at least 3 characters) to decline.');
      return;
    }
    setReviewingId(declineTargetId);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.reviewCollaboration(detail.id, declineTargetId, {
        decision: 'decline',
        decision_reason: declineReason.trim(),
      });
      setDeclineTargetId(null);
      setDeclineReason('');
      setFeedback('Collaboration request declined.');
      await loadDetail();
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to decline collaboration request.')
      );
    } finally {
      setReviewingId(null);
    }
  };

  if (loading) {
    return (
      <div
        role="status"
        data-testid="need-detail-loading"
        className="max-w-5xl mx-auto py-16 flex flex-col items-center justify-center text-center space-y-3"
      >
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
        <p className="text-sm font-semibold text-slate-800">Loading need details...</p>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="max-w-5xl mx-auto space-y-4">
        <Link
          href="/needs/pool"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Back to Need Pool</span>
        </Link>
        <div
          role="alert"
          data-testid="need-detail-error"
          className="rounded-2xl border border-rose-200 bg-rose-50 p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 text-rose-900"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <h1 className="text-sm font-bold">Could not load community need</h1>
              <p className="text-xs text-rose-800 mt-1">{error || 'Need not found.'}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={loadDetail}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-white border border-rose-300 text-xs font-semibold text-rose-800 shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry</span>
          </button>
        </div>
      </div>
    );
  }

  const myCollab = detail.my_collaboration;
  const isActiveCommitment =
    myCollab?.status === 'accepted' ||
    myCollab?.status === 'in_progress' ||
    myCollab?.status === 'completed';

  return (
    <div className="space-y-6 max-w-5xl mx-auto" data-testid="need-detail-page">
      {/* Breadcrumb navigation */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-4 text-xs">
          <Link
            href="/needs/pool"
            className="inline-flex items-center gap-1.5 font-semibold text-teal-700 hover:underline"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Need Pool</span>
          </Link>
          <span className="text-slate-300">|</span>
          <Link
            href="/needs/active"
            className="font-semibold text-slate-600 hover:text-teal-700 hover:underline"
          >
            My Active Needs
          </Link>
        </div>
        <button
          type="button"
          onClick={loadDetail}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh</span>
        </button>
      </div>

      {feedback && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900 font-medium"
        >
          {feedback}
        </div>
      )}
      {actionError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900 font-medium"
        >
          {actionError}
        </div>
      )}

      {/* Main Community Need Summary */}
      <section className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-2.5 py-0.5 rounded-full text-xs font-bold border ${getUrgencyStyle(
              detail.urgency
            )}`}
          >
            {formatUrgencyLabel(detail.urgency)} Urgency
          </span>
          <span
            data-testid="detail-overall-need-status"
            className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getNeedStatusStyle(
              detail.status
            )}`}
          >
            Overall Status: {formatNeedStatusLabel(detail.status)}
          </span>
          <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700 border border-slate-200">
            {formatCategoryLabel(detail.category)}
          </span>
        </div>

        <div>
          <h1 className="text-2xl font-bold text-slate-900">{detail.title}</h1>
          <p className="text-sm text-slate-600 mt-2 whitespace-pre-line leading-relaxed">
            {detail.description}
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 bg-slate-50 rounded-xl p-4 border border-slate-100 text-xs text-slate-700">
          <div className="space-y-0.5">
            <p className="text-[11px] font-semibold text-slate-500 flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5" /> Location (Privacy-Safe)
            </p>
            <p className="font-medium">{formatNeedLocation(detail)}</p>
          </div>
          <div className="space-y-0.5">
            <p className="text-[11px] font-semibold text-slate-500 flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5" /> Timeframe
            </p>
            <p className="font-medium">
              {detail.target_date
                ? `Target ${formatNeedDate(detail.target_date)}`
                : detail.timeframe_label || `Posted ${formatNeedDate(detail.created_at)}`}
            </p>
          </div>
          <div className="space-y-0.5">
            <p className="text-[11px] font-semibold text-slate-500 flex items-center gap-1">
              <ShieldCheck className="w-3.5 h-3.5" /> Source
            </p>
            <p className="font-medium" data-testid="detail-source-label">
              {detail.source_disclosed && detail.source_label
                ? detail.source_label
                : 'Undisclosed (privacy protected)'}
            </p>
          </div>
          <div className="space-y-0.5">
            <p className="text-[11px] font-semibold text-slate-500 flex items-center gap-1">
              <Users className="w-3.5 h-3.5" /> Multi-NGO Participation
            </p>
            <p className="font-medium">
              {detail.active_collaborators_count} collaborating NGO
              {detail.active_collaborators_count === 1 ? '' : 's'}
            </p>
          </div>
        </div>

        {/* Required Resources */}
        <div className="space-y-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
            <Package className="w-4 h-4" />
            <span>Required Resources</span>
          </h2>
          {detail.required_resources.length === 0 ? (
            <p className="text-xs text-slate-500">
              No itemized resource quantities specified.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {detail.required_resources.map((res, idx) => (
                <span
                  key={`detail-res-${idx}`}
                  className="px-3 py-1.5 rounded-lg bg-slate-100 text-slate-800 text-xs font-medium border border-slate-200"
                >
                  {res.name}: <strong>{res.quantity}</strong> {res.unit}
                </span>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Two-Column Collaboration Section */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Your NGO's Participation */}
        <section className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
            <HeartHandshake className="w-4 h-4 text-teal-600" />
            <h2 className="text-base font-bold text-slate-900">
              Your NGO’s Participation
            </h2>
          </div>

          {myCollab ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-600">Contribution Status</span>
                <span
                  data-testid="detail-my-collab-status"
                  className={`px-2.5 py-0.5 rounded-full font-semibold border ${getCollaborationStatusStyle(
                    myCollab.status
                  )}`}
                >
                  {formatCollaborationStatusLabel(myCollab.status)}
                </span>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                <p className="font-semibold text-slate-700">Proposed Contribution</p>
                <p className="text-slate-600">{myCollab.proposed_contribution}</p>
              </div>
              {myCollab.decision_reason && (
                <p className="text-slate-600">
                  <strong>Review note:</strong> {myCollab.decision_reason}
                </p>
              )}
              {isActiveCommitment && (
                <Link
                  href="/needs/active"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold"
                >
                  <ClipboardCheck className="w-4 h-4" />
                  <span>Manage in My Active Needs</span>
                </Link>
              )}
              {myCollab.status === 'requested' && (
                <button
                  type="button"
                  disabled={submittingRequest}
                  onClick={handleWithdraw}
                  className="px-3.5 py-1.5 rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50 font-semibold disabled:opacity-50"
                >
                  Withdraw Pending Request
                </button>
              )}
            </div>
          ) : null}

          {detail.can_request_collaboration && (
            <form onSubmit={handleRequestCollaboration} className="space-y-3 pt-1">
              <p className="text-xs text-slate-600">
                Submit a collaboration request to contribute to this need. Requests require
                approval and do not grant exclusive ownership.
              </p>
              <textarea
                rows={3}
                required
                value={proposedContribution}
                onChange={(e) => setProposedContribution(e.target.value)}
                placeholder="Describe what your NGO can contribute..."
                className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              <button
                type="submit"
                disabled={submittingRequest}
                data-testid="detail-request-collab-submit"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
              >
                <HeartHandshake className="w-4 h-4" />
                <span>{submittingRequest ? 'Submitting...' : 'Request Collaboration'}</span>
              </button>
            </form>
          )}
        </section>

        {/* Participating NGOs */}
        <section className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
            <Users className="w-4 h-4 text-teal-600" />
            <h2 className="text-base font-bold text-slate-900">
              Participating Organizations ({detail.active_collaborators_count})
            </h2>
          </div>

          {detail.active_collaborators.length === 0 ? (
            <p className="text-xs text-slate-500">
              No NGOs have accepted commitments on this need yet. Multiple organizations may
              collaborate once requests are approved.
            </p>
          ) : (
            <div className="space-y-2.5">
              {detail.active_collaborators.map((collab) => (
                <div
                  key={collab.organization_id}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-between gap-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-slate-900">
                      {collab.organization_name}
                    </p>
                    {collab.committed_at && (
                      <p className="text-[11px] text-slate-500">
                        Committed {formatNeedDate(collab.committed_at)}
                      </p>
                    )}
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${getCollaborationStatusStyle(
                      collab.status
                    )}`}
                  >
                    {formatCollaborationStatusLabel(collab.status)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Incoming Collaboration Request Review Panel (Authorized Reviewers Only) */}
      {detail.can_review_collaborations && (
        <section
          data-testid="incoming-collaboration-requests-section"
          className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4"
        >
          <div className="border-b border-slate-100 pb-3">
            <h2 className="text-base font-bold text-slate-900">
              Incoming Partner Collaboration Requests
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Review collaboration requests from partner NGOs for this need.
            </p>
          </div>

          {detail.incoming_collaboration_requests.length === 0 ? (
            <p className="text-xs text-slate-500">
              No partner collaboration requests received yet.
            </p>
          ) : (
            <div className="space-y-3">
              {detail.incoming_collaboration_requests.map((req) => (
                <div
                  key={req.id}
                  data-testid={`incoming-collab-req-${req.id}`}
                  className="p-4 rounded-xl border border-slate-200 bg-slate-50 space-y-2.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">
                      {req.organization_name || 'Partner NGO'}
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${getCollaborationStatusStyle(
                        req.status
                      )}`}
                    >
                      {formatCollaborationStatusLabel(req.status)}
                    </span>
                  </div>
                  <p className="text-slate-700">{req.proposed_contribution}</p>

                  {req.status === 'requested' && (
                    <div className="pt-1 flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={reviewingId === req.id}
                        data-testid={`approve-collab-btn-${req.id}`}
                        onClick={() => handleApproveRequest(req)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-50"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Approve Collaboration</span>
                      </button>
                      <button
                        type="button"
                        disabled={reviewingId === req.id}
                        data-testid={`decline-collab-btn-${req.id}`}
                        onClick={() => {
                          setDeclineTargetId(req.id);
                          setDeclineReason('');
                        }}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-300 bg-white hover:bg-rose-50 text-rose-700 font-semibold disabled:opacity-50"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Decline</span>
                      </button>
                    </div>
                  )}

                  {declineTargetId === req.id && (
                    <form onSubmit={handleDeclineRequest} className="pt-2 space-y-2">
                      <input
                        type="text"
                        required
                        value={declineReason}
                        onChange={(e) => setDeclineReason(e.target.value)}
                        placeholder="Provide brief reason for declining..."
                        className="w-full px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="submit"
                          disabled={reviewingId === req.id}
                          className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold"
                        >
                          Confirm Decline
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeclineTargetId(null)}
                          className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 font-semibold"
                        >
                          Cancel
                        </button>
                      </div>
                    </form>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
