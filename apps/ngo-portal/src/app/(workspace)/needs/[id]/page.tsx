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
  type NeedAuditLogEntry,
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
  const [proposedResources, setProposedResources] = useState<
    Array<{ name: string; quantity: string; unit: string }>
  >([]);
  const [submittingRequest, setSubmittingRequest] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Modify or cancel own collaboration
  const [editingCollab, setEditingCollab] = useState(false);
  const [editContributionText, setEditContributionText] = useState('');
  const [editResources, setEditResources] = useState<
    Array<{ name: string; quantity: string; unit: string }>
  >([]);
  const [editReason, setEditReason] = useState('');
  const [cancellingCollab, setCancellingCollab] = useState(false);
  const [cancelReason, setCancelReason] = useState('');

  // Incoming collaboration review state (only shown if detail.can_review_collaborations)
  const [reviewingId, setReviewingId] = useState<string | null>(null);
  const [declineTargetId, setDeclineTargetId] = useState<string | null>(null);
  const [declineReason, setDeclineReason] = useState('');

  // Independent Reporter verification, acceptance, release & immutable audit history
  const [auditLogs, setAuditLogs] = useState<NeedAuditLogEntry[]>([]);
  const [lifecycleBusy, setLifecycleBusy] = useState(false);
  const [lifecycleNote, setLifecycleNote] = useState('');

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
      if (typeof apiClient.needs.listAudit === 'function') {
        apiClient.needs
          .listAudit(needId)
          .then((res) => setAuditLogs(res.items || []))
          .catch(() => setAuditLogs([]));
      }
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

  const handleLifecycleVerify = async (decision: 'verify' | 'reject') => {
    if (!detail) return;
    if (decision === 'reject' && lifecycleNote.trim().length < 5) {
      setActionError('Please enter a rejection reason of at least 5 characters.');
      return;
    }
    setLifecycleBusy(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.verify(detail.id, {
        decision,
        notes: decision === 'verify' ? lifecycleNote.trim() || null : null,
        reason: decision === 'reject' ? lifecycleNote.trim() : null,
      });
      setLifecycleNote('');
      setFeedback(
        decision === 'verify'
          ? 'Need verified as legitimate. You can now Accept Responsibility or Release to the Verified Needs Pool.'
          : 'Submission rejected and excluded from the Verified Needs Pool.'
      );
      await loadDetail();
    } catch (err) {
      setActionError(getSafeUserErrorMessage(err, 'Unable to update verification status.'));
    } finally {
      setLifecycleBusy(false);
    }
  };

  const handleLifecycleAccept = async () => {
    if (!detail) return;
    setLifecycleBusy(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.accept(detail.id, { notes: lifecycleNote.trim() || null });
      setLifecycleNote('');
      setFeedback(
        'Accepted exclusive operational responsibility for this verified need. It is now listed in My Active Needs.'
      );
      await loadDetail();
      if (refreshDashboard) await refreshDashboard();
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(
          err,
          'Unable to accept responsibility. Another NGO may have already accepted this need.'
        )
      );
      await loadDetail();
    } finally {
      setLifecycleBusy(false);
    }
  };

  const handleLifecycleRelease = async () => {
    if (!detail) return;
    if (lifecycleNote.trim().length < 5) {
      setActionError('Please provide a reason (at least 5 characters) to release this verified need.');
      return;
    }
    setLifecycleBusy(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.release(detail.id, { reason: lifecycleNote.trim() });
      setLifecycleNote('');
      setFeedback('Released verified need into the Verified Needs Pool for other eligible NGOs.');
      await loadDetail();
      if (refreshDashboard) await refreshDashboard();
    } catch (err) {
      setActionError(getSafeUserErrorMessage(err, 'Unable to release this need.'));
    } finally {
      setLifecycleBusy(false);
    }
  };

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
      const normalizedResources = proposedResources
        .filter((r) => r.name.trim() && r.unit.trim() && Number(r.quantity) > 0)
        .map((r) => ({
          name: r.name.trim(),
          quantity: Number(r.quantity),
          unit: r.unit.trim(),
        }));
      await apiClient.needs.requestCollaboration(detail.id, {
        proposed_contribution: proposedContribution.trim(),
        ...(normalizedResources.length > 0
          ? { contributed_resources: normalizedResources }
          : {}),
      });
      setProposedContribution('');
      setProposedResources([]);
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

  const handleOpenEditCollab = () => {
    if (!detail?.my_collaboration) return;
    setEditContributionText(detail.my_collaboration.proposed_contribution);
    setEditResources(
      (detail.my_collaboration.contributed_resources || []).map((r) => ({
        name: r.name,
        quantity: String(r.quantity),
        unit: r.unit,
      }))
    );
    setEditReason('');
    setEditingCollab(true);
    setCancellingCollab(false);
  };

  const handleSaveModifiedCollab = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail?.my_collaboration) return;
    if (editContributionText.trim().length < 5) {
      setActionError('Contribution description must be at least 5 characters.');
      return;
    }
    setSubmittingRequest(true);
    setActionError(null);
    setFeedback(null);
    try {
      const normalized = editResources
        .filter((r) => r.name.trim() && r.unit.trim() && Number(r.quantity) > 0)
        .map((r) => ({
          name: r.name.trim(),
          quantity: Number(r.quantity),
          unit: r.unit.trim(),
        }));
      await apiClient.needs.updateCollaboration(detail.id, detail.my_collaboration.id, {
        proposed_contribution: editContributionText.trim(),
        contributed_resources: normalized,
        reason: editReason.trim() || null,
      });
      setEditingCollab(false);
      setEditReason('');
      setFeedback('Contribution details updated and recorded in the audit trail.');
      await loadDetail();
      if (refreshDashboard) await refreshDashboard();
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to modify contribution details.')
      );
    } finally {
      setSubmittingRequest(false);
    }
  };

  const handleCancelCollaboration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail?.my_collaboration) return;
    if (cancelReason.trim().length < 5) {
      setActionError('Please enter a cancellation reason (at least 5 characters).');
      return;
    }
    setSubmittingRequest(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.updateCollaboration(detail.id, detail.my_collaboration.id, {
        status: 'cancelled',
        reason: cancelReason.trim(),
      });
      setCancellingCollab(false);
      setCancelReason('');
      setFeedback('Commitment cancelled and recorded in the audit trail.');
      await loadDetail();
      if (refreshDashboard) await refreshDashboard();
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to cancel commitment.')
      );
    } finally {
      setSubmittingRequest(false);
    }
  };

  const handleOperationalTransition = async (nextStatus: 'in_progress' | 'completed') => {
    if (!detail?.my_collaboration) return;
    setSubmittingRequest(true);
    setActionError(null);
    setFeedback(null);
    try {
      await apiClient.needs.updateCollaboration(detail.id, detail.my_collaboration.id, {
        status: nextStatus,
        ...(nextStatus === 'completed' ? { progress_percent: 100 } : {}),
      });
      setFeedback(
        nextStatus === 'in_progress'
          ? 'Operational delivery started. Status updated to In Progress.'
          : 'Operational delivery marked as Completed.'
      );
      await loadDetail();
      if (refreshDashboard) {
        await refreshDashboard();
      }
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to update operational delivery status.')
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
          {detail.verification_status && (
            <span
              data-testid="detail-verification-status"
              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                detail.verification_status === 'verified'
                  ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                  : detail.verification_status === 'rejected'
                    ? 'bg-rose-50 text-rose-800 border-rose-200'
                    : 'bg-amber-50 text-amber-900 border-amber-200'
              }`}
            >
              {detail.verification_status === 'verified'
                ? 'Verified Legitimate'
                : detail.verification_status === 'rejected'
                  ? 'Rejected'
                  : 'Pending NGO Verification'}
            </span>
          )}
          {detail.occupancy_label && (
            <span
              data-testid="detail-occupancy-label"
              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                detail.is_occupied_by_other_ngo
                  ? 'bg-slate-100 text-slate-700 border-slate-300'
                  : detail.claimed_by_my_organization
                    ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                    : 'bg-teal-50 text-teal-800 border-teal-200'
              }`}
            >
              {detail.occupancy_label}
            </span>
          )}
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

        {/* Consolidated Multi-NGO Contribution Coverage */}
        {detail.contribution_summary &&
          (detail.contribution_summary.resource_coverage.length > 0 ||
            detail.contribution_summary.requested_count > 0 ||
            detail.contribution_summary.accepted_count > 0 ||
            detail.contribution_summary.in_progress_count > 0 ||
            detail.contribution_summary.completed_count > 0) && (
            <div
              data-testid="detail-contribution-summary"
              className="pt-3 border-t border-slate-100 space-y-2.5 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-bold uppercase tracking-wider text-slate-500">
                  Consolidated Multi-NGO Coverage
                </h2>
                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-900 border border-amber-200">
                    Pending Review: {detail.contribution_summary.requested_count}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200">
                    Accepted: {detail.contribution_summary.accepted_count}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200">
                    In Progress: {detail.contribution_summary.in_progress_count}
                  </span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
                    Completed: {detail.contribution_summary.completed_count}
                  </span>
                </div>
              </div>
              {detail.contribution_summary.resource_coverage.length > 0 && (
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-[11px] text-slate-500 uppercase">
                        <th className="py-2 px-3">Resource</th>
                        <th className="py-2 px-3">Required</th>
                        <th className="py-2 px-3">Confirmed Committed</th>
                        <th className="py-2 px-3">Pending Proposals</th>
                        <th className="py-2 px-3">Remaining Gap</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {detail.contribution_summary.resource_coverage.map((item, idx) => (
                        <tr key={`cov-${idx}`}>
                          <td className="py-2 px-3 font-semibold text-slate-800">
                            {item.name} ({item.unit})
                          </td>
                          <td className="py-2 px-3 text-slate-700">
                            {item.required_quantity != null ? item.required_quantity : '—'}
                          </td>
                          <td className="py-2 px-3 font-semibold text-teal-700">
                            {item.committed_quantity}
                          </td>
                          <td className="py-2 px-3 text-amber-800">
                            {item.pending_requested_quantity}
                          </td>
                          <td className="py-2 px-3 font-semibold text-slate-800">
                            {item.remaining_quantity != null ? item.remaining_quantity : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

        {/* GPS, Evidence & Advisory Review Signals */}
        {(detail.geo_latitude != null ||
          (detail.evidence_attachments && detail.evidence_attachments.length > 0) ||
          (detail.review_flags && detail.review_flags.length > 0)) && (
          <div className="pt-3 border-t border-slate-100 space-y-3 text-xs">
            {detail.geo_latitude != null && detail.geo_longitude != null && (
              <p className="text-slate-700">
                <strong>Captured GPS:</strong> {detail.geo_latitude.toFixed(6)},{' '}
                {detail.geo_longitude.toFixed(6)}
                {detail.geo_accuracy_meters != null
                  ? ` (±${Math.round(detail.geo_accuracy_meters)}m)`
                  : ''}
                {detail.geo_captured_at ? ` · ${formatNeedDate(detail.geo_captured_at)}` : ''}
              </p>
            )}
            {detail.evidence_attachments && detail.evidence_attachments.length > 0 && (
              <div className="space-y-1">
                <p className="font-bold text-slate-700">Private Supporting Evidence</p>
                <div className="flex flex-wrap gap-2">
                  {detail.evidence_attachments.map((att) => (
                    <a
                      key={att.id}
                      href={apiClient.needs.getEvidenceDownloadUrl(detail.id, att.id)}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800 font-medium border border-slate-200"
                    >
                      <span>{att.file_name}</span>
                    </a>
                  ))}
                </div>
              </div>
            )}
            {detail.review_flags && detail.review_flags.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 space-y-1 text-amber-900">
                <p className="font-bold">Advisory Review Signals (Human Verification Required)</p>
                {detail.review_flags.map((flag, i) => (
                  <p key={`detail-flag-${i}`}>
                    <strong>{flag.label}:</strong> {flag.detail}
                  </p>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Verification, Exclusive Acceptance & Pool Release Actions */}
        {(detail.can_verify || detail.can_accept_responsibility || detail.can_release_to_pool) && (
          <div
            data-testid="detail-lifecycle-actions"
            className="pt-4 border-t border-slate-200 space-y-3"
          >
            <p className="text-xs font-bold text-slate-800">
              NGO Verification &amp; Operational Responsibility
            </p>
            <textarea
              rows={2}
              value={lifecycleNote}
              onChange={(e) => setLifecycleNote(e.target.value)}
              placeholder="Enter verification notes, acceptance notes, or required reason for rejection / pool release..."
              className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <div className="flex flex-wrap items-center gap-2">
              {detail.can_verify && (
                <>
                  <button
                    type="button"
                    disabled={lifecycleBusy}
                    onClick={() => void handleLifecycleVerify('verify')}
                    data-testid="detail-verify-btn"
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Verify Legitimacy</span>
                  </button>
                  <button
                    type="button"
                    disabled={lifecycleBusy}
                    onClick={() => void handleLifecycleVerify('reject')}
                    data-testid="detail-reject-btn"
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold disabled:opacity-50"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    <span>Reject Claim</span>
                  </button>
                </>
              )}
              {detail.can_accept_responsibility && (
                <button
                  type="button"
                  disabled={lifecycleBusy}
                  onClick={() => void handleLifecycleAccept()}
                  data-testid="detail-accept-btn"
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
                >
                  <ClipboardCheck className="w-3.5 h-3.5" />
                  <span>Accept Responsibility</span>
                </button>
              )}
              {detail.can_release_to_pool && (
                <button
                  type="button"
                  disabled={lifecycleBusy}
                  onClick={() => void handleLifecycleRelease()}
                  data-testid="detail-release-btn"
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold disabled:opacity-50"
                >
                  <span>
                    {detail.claimed_by_my_organization
                      ? 'Release to Verified Pool'
                      : 'Decline & Release to Pool'}
                  </span>
                </button>
              )}
            </div>
          </div>
        )}

        {/* Immutable Audit History */}
        {auditLogs.length > 0 && (
          <div
            data-testid="detail-audit-history"
            className="pt-4 border-t border-slate-200 space-y-2 text-xs"
          >
            <h2 className="font-bold text-slate-800">Audit Trail (Read-Only)</h2>
            <ul className="space-y-1.5">
              {auditLogs.map((ev) => (
                <li
                  key={ev.id}
                  className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 flex flex-wrap items-center justify-between gap-2"
                >
                  <div>
                    <span className="font-semibold text-slate-900">
                      {ev.action.replace(/\./g, ' · ')}
                    </span>
                    <span className="text-slate-500">
                      {' '}
                      ({ev.actor_role}
                      {ev.organization_name ? ` · ${ev.organization_name}` : ''})
                    </span>
                    {ev.reason && (
                      <p className="text-slate-600 mt-0.5">Reason: {ev.reason}</p>
                    )}
                  </div>
                  <span className="text-[11px] text-slate-400">
                    {formatNeedDate(ev.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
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
                {myCollab.contributed_resources.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1.5">
                    {myCollab.contributed_resources.map((r, i) => (
                      <span
                        key={`my-res-${i}`}
                        className="px-2 py-0.5 rounded bg-white border border-slate-200 text-[11px] text-slate-700"
                      >
                        {r.name}: <strong>{r.quantity}</strong> {r.unit}
                      </span>
                    ))}
                  </div>
                )}
              </div>
              {myCollab.cancellation_reason && (
                <p className="text-rose-700">
                  <strong>Cancellation reason:</strong> {myCollab.cancellation_reason}
                </p>
              )}
              {myCollab.decision_reason && (
                <p className="text-slate-600">
                  <strong>Review note:</strong> {myCollab.decision_reason}
                </p>
              )}
              {(myCollab.status === 'requested' ||
                myCollab.status === 'accepted' ||
                myCollab.status === 'in_progress') && (
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    data-testid="detail-edit-collab-btn"
                    onClick={handleOpenEditCollab}
                    className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 font-semibold"
                  >
                    Modify Contribution
                  </button>
                  {(myCollab.status === 'accepted' ||
                    myCollab.status === 'in_progress') && (
                    <button
                      type="button"
                      data-testid="detail-cancel-collab-btn"
                      onClick={() => {
                        setCancellingCollab((prev) => !prev);
                        setEditingCollab(false);
                      }}
                      className="px-3 py-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 font-semibold"
                    >
                      Cancel Commitment
                    </button>
                  )}
                </div>
              )}
              {editingCollab && (
                <form
                  onSubmit={handleSaveModifiedCollab}
                  className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-2.5"
                >
                  <p className="font-bold text-slate-800">Modify Contribution Details</p>
                  <textarea
                    rows={2}
                    required
                    value={editContributionText}
                    onChange={(e) => setEditContributionText(e.target.value)}
                    className="w-full px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
                  />
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-700">Itemized Resources</span>
                      <button
                        type="button"
                        onClick={() =>
                          setEditResources((prev) => [
                            ...prev,
                            { name: '', quantity: '1', unit: 'units' },
                          ])
                        }
                        className="text-[11px] font-semibold text-teal-700 hover:underline"
                      >
                        + Add Resource
                      </button>
                    </div>
                    {editResources.map((row, idx) => (
                      <div key={`edit-res-row-${idx}`} className="flex gap-1.5">
                        <input
                          type="text"
                          value={row.name}
                          onChange={(e) =>
                            setEditResources((prev) =>
                              prev.map((it, i) =>
                                i === idx ? { ...it, name: e.target.value } : it
                              )
                            )
                          }
                          placeholder="Resource name"
                          className="flex-1 px-2 py-1 rounded border border-slate-300 bg-white text-xs"
                        />
                        <input
                          type="number"
                          min="0.1"
                          step="any"
                          value={row.quantity}
                          onChange={(e) =>
                            setEditResources((prev) =>
                              prev.map((it, i) =>
                                i === idx ? { ...it, quantity: e.target.value } : it
                              )
                            )
                          }
                          placeholder="Qty"
                          className="w-20 px-2 py-1 rounded border border-slate-300 bg-white text-xs"
                        />
                        <input
                          type="text"
                          value={row.unit}
                          onChange={(e) =>
                            setEditResources((prev) =>
                              prev.map((it, i) =>
                                i === idx ? { ...it, unit: e.target.value } : it
                              )
                            )
                          }
                          placeholder="Unit"
                          className="w-24 px-2 py-1 rounded border border-slate-300 bg-white text-xs"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setEditResources((prev) => prev.filter((_, i) => i !== idx))
                          }
                          className="px-2 py-1 rounded border border-slate-300 bg-white text-rose-700"
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                  <input
                    type="text"
                    value={editReason}
                    onChange={(e) => setEditReason(e.target.value)}
                    placeholder="Optional audit note for modification..."
                    className="w-full px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs"
                  />
                  <div className="flex gap-2">
                    <button
                      type="submit"
                      disabled={submittingRequest}
                      className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold"
                    >
                      Save Changes
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingCollab(false)}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 font-semibold"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              )}
              {cancellingCollab && (
                <form
                  onSubmit={handleCancelCollaboration}
                  className="p-3 rounded-xl border border-rose-200 bg-rose-50 space-y-2"
                >
                  <p className="font-bold text-rose-900">
                    Cancel Accepted Commitment (Audit Reason Required)
                  </p>
                  <input
                    type="text"
                    required
                    value={cancelReason}
                    onChange={(e) => setCancelReason(e.target.value)}
                    placeholder="Explain why your NGO is cancelling this commitment..."
                    className="w-full px-3 py-1.5 rounded-lg border border-rose-300 bg-white text-xs"
                  />
                  <div className="flex gap-2">
                    <button
                      type="submit"
                      disabled={submittingRequest}
                      data-testid="detail-confirm-cancel-collab-btn"
                      className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold"
                    >
                      Confirm Cancellation
                    </button>
                    <button
                      type="button"
                      onClick={() => setCancellingCollab(false)}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 font-semibold"
                    >
                      Keep Commitment
                    </button>
                  </div>
                </form>
              )}
              {isActiveCommitment && (
                <div className="space-y-3 pt-1">
                  {detail.claimed_by_my_organization && (
                    <div
                      data-testid="detail-exclusive-owner-banner"
                      className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900"
                    >
                      <p className="font-bold">Accepted for Operational Delivery</p>
                      <p className="mt-0.5 text-[11px] text-emerald-800">
                        Your NGO holds exclusive operational responsibility for this verified field submission.
                      </p>
                    </div>
                  )}
                  <div className="flex flex-wrap items-center gap-2">
                    {myCollab.status === 'accepted' && (
                      <button
                        type="button"
                        disabled={submittingRequest}
                        data-testid="detail-start-work-btn"
                        onClick={() => void handleOperationalTransition('in_progress')}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-700 text-white font-semibold disabled:opacity-50"
                      >
                        <span>Start Operational Work</span>
                      </button>
                    )}
                    {(myCollab.status === 'accepted' || myCollab.status === 'in_progress') && (
                      <button
                        type="button"
                        disabled={submittingRequest}
                        data-testid="detail-complete-work-btn"
                        onClick={() => void handleOperationalTransition('completed')}
                        className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-50"
                      >
                        <CheckCircle2 className="w-4 h-4" />
                        <span>Mark Delivery Complete</span>
                      </button>
                    )}
                    <Link
                      href="/needs/active"
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold"
                    >
                      <ClipboardCheck className="w-4 h-4" />
                      <span>Manage in My Active Needs</span>
                    </Link>
                    {(myCollab.status === 'accepted' || myCollab.status === 'in_progress') && (
                      <>
                        <Link
                          href={`/assignments?need_id=${detail.id}&collaboration_id=${myCollab.id}`}
                          data-testid="detail-coordinate-volunteers-link"
                          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-teal-300 bg-teal-50 hover:bg-teal-100 text-teal-800 font-semibold"
                        >
                          <Users className="w-4 h-4" />
                          <span>Coordinate Volunteer Assignments</span>
                        </Link>
                        <Link
                          href={`/deliveries?need_id=${detail.id}&collaboration_id=${myCollab.id}`}
                          data-testid="detail-manage-deliveries-link"
                          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-sky-300 bg-sky-50 hover:bg-sky-100 text-sky-800 font-semibold"
                        >
                          <ClipboardCheck className="w-4 h-4" />
                          <span>Manage Deliveries & Impact</span>
                        </Link>
                      </>
                    )}
                  </div>
                </div>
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
              <div className="space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-700">
                    Itemized Resource Commitment (Optional)
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      const firstReq = detail.required_resources[0];
                      setProposedResources((prev) => [
                        ...prev,
                        firstReq
                          ? {
                              name: firstReq.name,
                              quantity: String(firstReq.quantity),
                              unit: firstReq.unit,
                            }
                          : { name: '', quantity: '1', unit: 'units' },
                      ]);
                    }}
                    className="text-[11px] font-semibold text-teal-700 hover:underline"
                  >
                    + Add Resource Item
                  </button>
                </div>
                {proposedResources.map((row, idx) => (
                  <div key={`req-res-row-${idx}`} className="flex gap-1.5">
                    <input
                      type="text"
                      value={row.name}
                      onChange={(e) =>
                        setProposedResources((prev) =>
                          prev.map((it, i) =>
                            i === idx ? { ...it, name: e.target.value } : it
                          )
                        )
                      }
                      placeholder="Resource name"
                      className="flex-1 px-2 py-1 rounded border border-slate-300 text-xs"
                    />
                    <input
                      type="number"
                      min="0.1"
                      step="any"
                      value={row.quantity}
                      onChange={(e) =>
                        setProposedResources((prev) =>
                          prev.map((it, i) =>
                            i === idx ? { ...it, quantity: e.target.value } : it
                          )
                        )
                      }
                      placeholder="Qty"
                      className="w-20 px-2 py-1 rounded border border-slate-300 text-xs"
                    />
                    <input
                      type="text"
                      value={row.unit}
                      onChange={(e) =>
                        setProposedResources((prev) =>
                          prev.map((it, i) =>
                            i === idx ? { ...it, unit: e.target.value } : it
                          )
                        )
                      }
                      placeholder="Unit"
                      className="w-24 px-2 py-1 rounded border border-slate-300 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setProposedResources((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="px-2 py-1 rounded border border-slate-300 text-rose-700"
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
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
