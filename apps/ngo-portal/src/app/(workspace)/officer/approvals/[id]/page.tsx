'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Loader2,
  RotateCcw,
  ShieldCheck,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovalDetailResponse,
  type NeedApprovalDecision,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  CATEGORY_LABELS,
  URGENCY_LABELS,
  URGENCY_STYLES,
  WORKFLOW_STATUS_LABELS,
  WORKFLOW_STATUS_STYLES,
  formatOfficerDateTime,
  formatRoleLabel,
} from '@/components/officer/officer-utils';

export default function OfficerApprovalDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const { context, refreshCounts } = useOfficerWorkspace();

  const [detail, setDetail] = useState<ApprovalDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [sensitivityUpdating, setSensitivityUpdating] = useState(false);

  const [confirmDecision, setConfirmDecision] = useState<NeedApprovalDecision | null>(null);
  const [decisionReason, setDecisionReason] = useState('');

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.needsOfficer.getApproval(id);
      setDetail(data);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load approval review details.'));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleDirectReturnForCorrection = async () => {
    setSubmitting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      await apiClient.needsOfficer.decideApproval(id, {
        decision: 'returned_for_correction',
      });
      await refreshCounts();
      router.push(`/officer/drafts/${id}`);
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to open Need Draft for correction.')
      );
      setSubmitting(false);
    }
  };

  const handleToggleSensitivity = async (nextSensitive: boolean) => {
    if (!detail) return;
    setSensitivityUpdating(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const updated = await apiClient.needsOfficer.updateApprovalSensitivity(id, {
        is_sensitive_or_high_impact: nextSensitive,
      });
      setDetail(updated);
      setActionSuccess(
        nextSensitive
          ? 'Marked as sensitive — two independent officer approvals are now required.'
          : 'Removed sensitive classification — standard verification (one officer approval) now applies.'
      );
      await refreshCounts();
    } catch (err) {
      setActionError(
        getSafeUserErrorMessage(err, 'Unable to update sensitivity classification.')
      );
    } finally {
      setSensitivityUpdating(false);
    }
  };

  const handleConfirmDecision = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confirmDecision) return;
    setSubmitting(true);
    setActionError(null);
    setActionSuccess(null);
    try {
      const updated = await apiClient.needsOfficer.decideApproval(id, {
        decision: confirmDecision,
        reason: decisionReason.trim() || undefined,
      });
      setDetail(updated);
      setConfirmDecision(null);
      setDecisionReason('');
      if (updated.workflow_status === 'approved') {
        setActionSuccess(
          'Need approved and handed off to your NGO’s My Active Needs workflow.'
        );
      } else if (updated.workflow_status === 'awaiting_additional_approval') {
        setActionSuccess(
          'Step 1 approval recorded. Awaiting second authorized approver under NGO policy.'
        );
      } else if (updated.workflow_status === 'returned_for_correction') {
        setActionSuccess('Need returned to Drafts for correction.');
      } else if (updated.workflow_status === 'rejected') {
        setActionSuccess('Need rejected and recorded in audit history.');
      }
      await refreshCounts();
    } catch (err) {
      setActionError(getSafeUserErrorMessage(err, 'Approval decision failed.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-slate-500">
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading approval summary...</span>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="bg-white rounded-xl border border-rose-200 p-6 space-y-2 text-xs">
        <p className="font-bold text-rose-700">{error || 'Approval record not found.'}</p>
        <Link href="/officer/approvals" className="text-teal-700 font-semibold underline">
          Back to Approval Queue
        </Link>
      </div>
    );
  }

  const isDecidable =
    detail.workflow_status === 'pending_approval' ||
    detail.workflow_status === 'awaiting_additional_approval';

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <Link
          href="/officer/approvals"
          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-teal-700"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Approval Queue
        </Link>
        <h1 className="text-xl font-bold text-slate-900">{detail.title}</h1>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span
            className={`px-2 py-0.5 rounded-full border font-semibold ${WORKFLOW_STATUS_STYLES[detail.workflow_status]}`}
          >
            {WORKFLOW_STATUS_LABELS[detail.workflow_status]}
          </span>
          <span
            className={`px-2 py-0.5 rounded-full border font-semibold ${URGENCY_STYLES[detail.urgency]}`}
          >
            {URGENCY_LABELS[detail.urgency]} Urgency
          </span>
          <span
            data-testid="approval-sensitivity-badge"
            className={`px-2 py-0.5 rounded-full border font-semibold ${
              detail.is_sensitive_or_high_impact
                ? 'bg-amber-50 border-amber-300 text-amber-900'
                : 'bg-slate-100 border-slate-200 text-slate-700'
            }`}
          >
            {detail.is_sensitive_or_high_impact ? 'Sensitive Need' : 'Standard (Non-Sensitive)'}
          </span>
          <span className="text-slate-600 font-medium">
            Approvals: {detail.completed_approvals_count} / {detail.required_approvals_count}
          </span>
        </div>
      </div>

      {actionSuccess && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs flex items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {actionSuccess}
          </span>
          {detail.workflow_status === 'approved' && (
            <Link
              href="/needs/active"
              className="font-bold underline text-emerald-900 shrink-0"
            >
              Open My Active Needs
            </Link>
          )}
        </div>
      )}

      {actionError && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {/* Policy & Action Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="text-xs space-y-1.5">
          <p
            data-testid="approval-policy-label"
            className="font-bold text-slate-900 flex items-center gap-1.5"
          >
            <ShieldCheck className="w-4 h-4 text-teal-600" />
            <span>
              {detail.is_sensitive_or_high_impact
                ? 'Sensitive need — two independent officer approvals required.'
                : 'Standard verification — one officer approval required.'}
            </span>
          </p>
          {isDecidable && context?.can_manage_drafts && (
            <label className="inline-flex items-center gap-2 text-[11px] text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                data-testid="approval-sensitivity-toggle"
                disabled={sensitivityUpdating || submitting}
                checked={detail.is_sensitive_or_high_impact}
                onChange={(e) => handleToggleSensitivity(e.target.checked)}
                className="rounded border-slate-300 text-teal-600"
              />
              <span>
                {sensitivityUpdating
                  ? 'Updating sensitivity...'
                  : 'Sensitive need (requires 2 independent officers; urgency alone does not require dual approval)'}
              </span>
            </label>
          )}
          {!detail.can_caller_approve_now && detail.cannot_approve_reason && (
            <p className="text-amber-800 font-medium">{detail.cannot_approve_reason}</p>
          )}
        </div>
        {isDecidable && (
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              disabled={!detail.can_caller_approve_now || submitting}
              onClick={() => {
                setDecisionReason('');
                setConfirmDecision('approved');
              }}
              data-testid="approval-approve-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-40"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              Approve
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={handleDirectReturnForCorrection}
              data-testid="approval-return-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-semibold"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Return for Correction
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => {
                setDecisionReason('');
                setConfirmDecision('rejected');
              }}
              data-testid="approval-reject-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
            >
              <XCircle className="w-3.5 h-3.5" />
              Reject
            </button>
          </div>
        )}
      </div>

      {/* Confirmation Notices */}
      {detail.fields_requiring_confirmation.length > 0 && (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-xs space-y-1.5">
          <p className="font-bold text-amber-900 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" />
            Items Requiring Reviewer Confirmation
          </p>
          <ul className="list-disc pl-5 text-amber-900 space-y-0.5">
            {detail.fields_requiring_confirmation.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Concise Review Summary of all 8 Approved Formal Fields */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <section className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 text-xs">
          <h2 className="text-sm font-bold text-slate-900">Formal Need Review Summary</h2>
          <div>
            <span className="text-slate-400 block mb-0.5">Description</span>
            <p className="text-slate-700 whitespace-pre-wrap leading-relaxed">
              {detail.description}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-100">
            <div>
              <span className="text-slate-400 block">Address / Location (Internal)</span>
              <span className="font-semibold text-slate-800">
                {[
                  detail.address_line,
                  detail.locality,
                  detail.city,
                  detail.district,
                  detail.state_province,
                  detail.pin_code ? `PIN ${detail.pin_code}` : null,
                  detail.country_code,
                ]
                  .filter(Boolean)
                  .join(', ')}
              </span>
            </div>
            <div>
              <span className="text-slate-400 block">Category &amp; Urgency</span>
              <span className="font-semibold text-slate-800">
                {CATEGORY_LABELS[detail.category]} • {URGENCY_LABELS[detail.urgency]}
              </span>
            </div>
            <div>
              <span className="text-slate-400 block">Manpower Requirement</span>
              <span className="font-semibold text-slate-800">
                {detail.manpower_required
                  ? `Yes — Minimum ${detail.min_manpower_required ?? 0} people`
                  : 'No additional general manpower required'}
              </span>
            </div>
            <div>
              <span className="text-slate-400 block">NGO Contact Details</span>
              <span className="font-semibold text-slate-800">
                {detail.contact_name || '—'}
                {detail.contact_phone ? ` • ${detail.contact_phone}` : ''}
                {detail.contact_email ? ` • ${detail.contact_email}` : ''}
              </span>
            </div>
          </div>

          <div className="pt-3 border-t border-slate-100">
            <span className="text-slate-400 block mb-1.5">
              Quantities &amp; Supply Requirements ({detail.required_resources?.length || 0})
            </span>
            {!detail.required_resources || detail.required_resources.length === 0 ? (
              <p className="text-slate-500">No specific item quantities listed.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {detail.required_resources.map((res, idx) => (
                  <span
                    key={`${res.name}-${idx}`}
                    className="px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 font-semibold text-slate-800"
                  >
                    {res.name}: {res.quantity} {res.unit}
                  </span>
                ))}
              </div>
            )}
          </div>

          {detail.ai_provenance && (
            <div
              data-testid="approval-ai-provenance-summary"
              className="pt-3 border-t border-slate-100 text-[11px] text-amber-900 space-y-1"
            >
              <p className="font-semibold">
                {detail.ai_provenance.external_ai_used
                  ? `AI-assisted intake/draft (${String(detail.ai_provenance.provider_id || 'provider')} / ${String(detail.ai_provenance.model_id || 'model')}) used prior to human officer review.`
                  : 'AI-assisted draft synthesis was used before officer verification and review.'}
              </p>
              {Array.isArray(detail.ai_provenance.human_edited_fields) &&
                detail.ai_provenance.human_edited_fields.length > 0 && (
                  <p className="text-emerald-800">
                    Officer edited/confirmed fields:{' '}
                    {(detail.ai_provenance.human_edited_fields as string[]).join(', ')}
                  </p>
                )}
            </div>
          )}

          <div className="pt-3 border-t border-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
              <span className="text-slate-400">
                Required Categories, Skills &amp; Skilled People
              </span>
              {detail.required_skills.length > 0 && (
                <span className="text-[11px] font-bold text-teal-800 bg-teal-50 border border-teal-200 px-2 py-0.5 rounded-full">
                  Total skilled people:{' '}
                  {detail.required_skills.reduce((sum, item) => sum + (item.min_people || 0), 0)}
                </span>
              )}
            </div>
            {detail.required_skills.length === 0 ? (
              <p className="text-slate-500">No specialized skills listed.</p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {detail.required_skills.map((s) => (
                  <span
                    key={s.skill_code}
                    className="px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 font-semibold text-slate-800 inline-flex items-center gap-1.5"
                  >
                    {s.category_label && (
                      <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-medium text-slate-500">
                        {s.category_label}
                      </span>
                    )}
                    <span>
                      {s.skill_label || s.skill_code}: {s.min_people} min
                    </span>
                  </span>
                ))}
              </div>
            )}
          </div>

          {detail.assessment_group_id && (
            <div className="pt-3 border-t border-slate-100">
              <span className="text-slate-400 block">Assessment Group</span>
              <Link
                href={`/officer/groups/${detail.assessment_group_id}`}
                className="text-teal-700 font-semibold hover:underline"
              >
                {detail.assessment_group_title || detail.assessment_group_id}
              </Link>
            </div>
          )}
        </section>

        {/* Source Submissions & Approval History */}
        <div className="space-y-5">
          <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-2.5 text-xs">
            <h2 className="text-sm font-bold text-slate-900">
              Source Submissions ({detail.source_submissions.length})
            </h2>
            {detail.source_submissions.length === 0 ? (
              <p className="text-slate-500">No source submissions linked.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {detail.source_submissions.map((s) => (
                  <li key={s.id} className="py-2">
                    <Link
                      href={`/officer/submissions/${s.id}`}
                      className="font-semibold text-teal-700 hover:underline block"
                    >
                      {s.title}
                    </Link>
                    <p className="text-[11px] text-slate-500">
                      {s.submitter_name} • {s.attachment_count} attachment(s)
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-2.5 text-xs">
            <h2 className="text-sm font-bold text-slate-900">Approval Trail</h2>
            {detail.approval_history.length === 0 ? (
              <p className="text-slate-500">No approval decisions recorded yet.</p>
            ) : (
              <ul className="space-y-2">
                {detail.approval_history.map((rec) => (
                  <li key={rec.id} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                    <p className="font-bold text-slate-800">
                      Step {rec.step_number}: {rec.decision.replace(/_/g, ' ').toUpperCase()}
                    </p>
                    <p className="text-[11px] text-slate-600">
                      {rec.approver_name} ({formatRoleLabel(rec.approver_role)})
                    </p>
                    {rec.reason && (
                      <p className="text-[11px] text-slate-700 mt-1">Reason: {rec.reason}</p>
                    )}
                    <p className="text-[10px] text-slate-400 mt-0.5">
                      {formatOfficerDateTime(rec.decided_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {detail.audit_history && detail.audit_history.length > 0 && (
            <section
              data-testid="approval-audit-history"
              className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-2.5 text-xs"
            >
              <h2 className="text-sm font-bold text-slate-900">Audit Trail</h2>
              <ul className="divide-y divide-slate-100 max-h-56 overflow-y-auto">
                {detail.audit_history.map((log) => (
                  <li key={log.id} className="py-1.5 text-[11px]">
                    <p className="font-semibold text-slate-800">{log.action}</p>
                    <p className="text-slate-500">
                      {log.actor_name} • {formatOfficerDateTime(log.created_at)}
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>

      {/* Consequential Action Confirmation Modal */}
      {confirmDecision && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">
                {confirmDecision === 'approved' && 'Confirm Need Approval'}
                {confirmDecision === 'returned_for_correction' && 'Return Need for Correction'}
                {confirmDecision === 'rejected' && 'Confirm Need Rejection'}
              </h2>
              <button
                type="button"
                onClick={() => setConfirmDecision(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleConfirmDecision} className="p-5 space-y-3.5 text-xs">
              <p className="text-slate-600">
                {confirmDecision === 'approved'
                  ? detail.completed_approvals_count + 1 >= detail.required_approvals_count
                    ? 'Approving this Need completes authorization and hands it off into your NGO’s My Active Needs workflow. It will remain NGO-internal and will NOT automatically enter the Need Pool.'
                    : 'This records Step 1 approval. The Need will remain pending until a second distinct authorized approver completes approval.'
                  : confirmDecision === 'returned_for_correction'
                    ? 'Specify the corrections needed. The draft will return to Need Drafts.'
                    : 'Provide a clear reason for rejecting this formal Need.'}
              </p>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  {confirmDecision === 'approved' ? 'Approval Note (Optional)' : 'Reason *'}
                </label>
                <textarea
                  required={confirmDecision !== 'approved'}
                  minLength={confirmDecision !== 'approved' ? 5 : undefined}
                  rows={3}
                  value={decisionReason}
                  onChange={(e) => setDecisionReason(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmDecision(null)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  data-testid="confirm-approval-decision-btn"
                  className={`px-4 py-2 rounded-lg text-white font-semibold disabled:opacity-50 ${
                    confirmDecision === 'approved'
                      ? 'bg-emerald-600 hover:bg-emerald-700'
                      : confirmDecision === 'rejected'
                        ? 'bg-rose-600 hover:bg-rose-700'
                        : 'bg-amber-600 hover:bg-amber-700'
                  }`}
                >
                  {submitting ? 'Submitting...' : 'Confirm Decision'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
