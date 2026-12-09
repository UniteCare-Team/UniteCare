'use client';

import React, { use, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  AlertOctagon,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Clock,
  Download,
  Flame,
  HelpCircle,
  History,
  Loader2,
  Lock,
  MapPin,
  MinusCircle,
  Paperclip,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  UserCheck,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedUrgency,
  type OfficerNeedRequestDetail,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  formatCategoryLabel,
  formatNeedLocation,
  getUrgencyStyle,
} from '@/components/needs/needs-utils';
import { formatFileSize, formatOfficerDateTime } from '@/components/officer/officer-utils';
import { NeedRequestReviewActions } from '@/components/needs/NeedRequestReviewActions';

function formatNeedAuditAction(action: string): string {
  switch (action) {
    case 'need.submitted':
      return 'Request Submitted by Reporter';
    case 'need.inquiry_requested':
      return 'Inquiry Requested by Needs Officer';
    case 'need.inquiry_responded':
      return 'Reporter Responded to Inquiry';
    case 'need.accepted_into_field_workflow':
      return 'Accepted into Field Submission Workflow';
    case 'need.marked_invalid':
      return 'Marked Invalid / Rejected';
    case 'need.verification_started':
      return 'Verification Review Started';
    case 'need.verified':
      return 'Verified Legitimate';
    case 'need.rejected':
      return 'Rejected';
    case 'need.accepted_exclusive':
      return 'Accepted Exclusive Responsibility';
    case 'need.declined_and_released_to_pool':
    case 'need.released_to_pool':
      return 'Released to Verified Needs Pool';
    default:
      return action
        .replace(/^need\./, '')
        .replace(/[._]+/g, ' ')
        .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }
}

function UrgencyPill({ urgency }: { urgency: NeedUrgency }) {
  const Icon =
    urgency === 'critical'
      ? AlertOctagon
      : urgency === 'high'
        ? Flame
        : urgency === 'medium'
          ? Clock
          : MinusCircle;
  const label =
    urgency === 'critical'
      ? 'Critical Priority'
      : urgency === 'high'
        ? 'High Priority'
        : urgency === 'medium'
          ? 'Moderate Priority'
          : 'Low Priority';

  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border text-[11px] font-bold ${getUrgencyStyle(
        urgency
      )}`}
    >
      <Icon className="w-3 h-3 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}

export default function OfficerNeedRequestDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const { context, selectedBranchId, refreshCounts } = useOfficerWorkspace();

  const [request, setRequest] = useState<OfficerNeedRequestDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const detail = await apiClient.needsOfficer.getRequest(id);
      setRequest(detail);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load this Need Request or you are not authorized to view it.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleRefreshAll = useCallback(async () => {
    await Promise.all([loadDetail(), refreshCounts()]);
  }, [loadDetail, refreshCounts]);

  const handleDownloadEvidence = async (attachmentId: string, fileName: string) => {
    if (!request) return;
    setDownloadingId(attachmentId);
    setDownloadError(null);
    try {
      const binary = await apiClient.fetchBinary(
        `/needs/${request.id}/attachments/${attachmentId}/download`
      );
      const url = URL.createObjectURL(binary.blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = binary.fileName || fileName;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDownloadError(
        getSafeUserErrorMessage(err, 'Unable to download private evidence attachment.')
      );
    } finally {
      setDownloadingId(null);
    }
  };

  if (loading && !request) {
    return (
      <div
        role="status"
        data-testid="need-request-detail-loading"
        className="py-16 flex flex-col items-center justify-center text-slate-500"
      >
        <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
        <span className="text-xs">Loading Need Request details...</span>
      </div>
    );
  }

  if (error || !request) {
    return (
      <div
        role="alert"
        data-testid="need-request-detail-error"
        className="bg-white rounded-xl border border-rose-200 p-6 space-y-3"
      >
        <div className="flex items-center gap-2 text-rose-700 font-bold text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>Unable to view Need Request</span>
        </div>
        <p className="text-xs text-slate-600">{error || 'Request not found.'}</p>
        <Link
          href="/officer/requests"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Back to Need Requests</span>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5" data-testid="officer-need-request-detail-page">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <nav
            aria-label="Breadcrumb"
            className="text-[11px] font-medium text-slate-500 flex flex-wrap items-center gap-1.5"
          >
            <Link href="/officer/overview" className="hover:text-teal-700">
              Officer Overview
            </Link>
            <span aria-hidden="true">/</span>
            <Link href="/officer/requests" className="hover:text-teal-700">
              Need Requests
            </Link>
            <span aria-hidden="true">/</span>
            <span className="text-slate-800 font-semibold">{request.reporter_reference}</span>
          </nav>
          <Link
            href="/officer/requests"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-teal-700"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>All Need Requests</span>
          </Link>
        </div>

        <button
          type="button"
          onClick={() => void handleRefreshAll()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {actionBanner && (
        <div
          role="status"
          data-testid="need-request-detail-success"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center justify-between gap-3 text-xs text-emerald-900"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span className="font-medium">{actionBanner}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionBanner(null)}
            aria-label="Dismiss notification"
            className="text-emerald-700 hover:text-emerald-900"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Accepted / Occupied / Invalid Status Banners */}
      {request.claimed_by_my_organization && request.accepted_field_submission_id && (
        <div
          data-testid="need-request-accepted-banner"
          className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs"
        >
          <div className="space-y-0.5 text-emerald-950">
            <p className="font-bold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>Accepted into Field Submission Workflow</span>
            </p>
            <p className="text-emerald-800">
              Your NGO holds exclusive operational responsibility. Continue field verification,
              assessment grouping, draft creation, and human approval inside the Field
              Submission record.
            </p>
          </div>
          <Link
            href={`/officer/submissions/${request.accepted_field_submission_id}`}
            data-testid="continue-field-submission-btn"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white font-semibold shrink-0"
          >
            <span>Open Field Submission</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      {request.is_occupied_by_other_ngo && (
        <div
          data-testid="need-request-occupied-banner"
          className="rounded-xl border border-slate-300 bg-slate-100 p-4 flex items-start gap-2.5 text-xs text-slate-800"
        >
          <ShieldAlert className="w-4 h-4 text-slate-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-bold">Accepted by Another Verified NGO</p>
            <p className="mt-0.5 text-slate-600">
              Another organization has already claimed exclusive responsibility for this request
              {request.claimed_at ? ` on ${formatOfficerDateTime(request.claimed_at)}` : ''}.
              Duplicate field submissions cannot be opened.
            </p>
          </div>
        </div>
      )}

      {request.verification_status === 'rejected' && (
        <div
          data-testid="need-request-invalid-banner"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex items-start gap-2.5 text-xs text-rose-900"
        >
          <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-bold">
              Marked Invalid{request.invalid_category ? ` (${request.invalid_category.replace(/_/g, ' ')})` : ''}
            </p>
            {request.rejection_reason && <p>{request.rejection_reason}</p>}
            <p className="text-[11px] text-rose-700">
              Excluded from the Verified Needs Pool and Active Needs. Original submission and
              audit records remain preserved.
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Main Source Inspection */}
        <div className="lg:col-span-8 space-y-4">
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div className="flex flex-wrap items-center gap-2">
                <UrgencyPill urgency={request.urgency} />
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 text-[11px] font-semibold">
                  <UserCheck className="w-3 h-3" />
                  <span>
                    {request.source_label} · {request.reporter_reference}
                  </span>
                </span>
                <span className="px-2.5 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 text-[11px] font-semibold">
                  {request.occupancy_label}
                </span>
              </div>
              <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                <Lock className="w-3 h-3" /> Original Reporter Submission (Immutable)
              </span>
            </div>

            <div className="space-y-2">
              <h1 className="text-lg font-bold text-slate-900 break-words">
                {request.title}
              </h1>
              <p className="text-xs text-slate-700 whitespace-pre-wrap leading-relaxed break-words">
                {request.description}
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-100 text-xs">
              <div>
                <span className="text-slate-400 block">Category &amp; Distribution</span>
                <span className="font-semibold text-slate-800">
                  {formatCategoryLabel(request.category)} ·{' '}
                  {request.distribution_mode === 'specific_ngo'
                    ? `Targeted (${request.target_organization_name || 'Your NGO'})`
                    : 'All Eligible NGOs'}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">Submitted Timestamp</span>
                <span className="font-semibold text-slate-800">
                  {formatOfficerDateTime(request.created_at)}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">Privacy-Safe Location</span>
                <span className="font-semibold text-slate-800 inline-flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                  <span>
                    {formatNeedLocation(request)}
                    {request.pin_code ? ` (PIN ${request.pin_code})` : ''}
                  </span>
                </span>
                {(request.ward_or_gp || request.landmark) && (
                  <span className="block text-[11px] text-slate-500 mt-0.5">
                    {[request.ward_or_gp, request.landmark].filter(Boolean).join(' · ')}
                  </span>
                )}
              </div>
              <div>
                <span className="text-slate-400 block">Affected Scope</span>
                <span className="font-semibold text-slate-800">
                  {request.affected_families_count != null
                    ? `${request.affected_families_count} families`
                    : 'Families not stated'}
                  {' · '}
                  {request.affected_people_count != null
                    ? `${request.affected_people_count} people`
                    : 'People not stated'}
                </span>
              </div>
              {request.has_gps && request.geo_latitude != null && request.geo_longitude != null && (
                <div className="sm:col-span-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-[11px] text-slate-700">
                  <span className="font-semibold text-slate-900">Captured GPS: </span>
                  {request.geo_latitude.toFixed(5)}, {request.geo_longitude.toFixed(5)}
                  {request.geo_accuracy_meters != null
                    ? ` (±${Math.round(request.geo_accuracy_meters)}m)`
                    : ''}
                  {request.geo_captured_at
                    ? ` · ${formatOfficerDateTime(request.geo_captured_at)}`
                    : ''}
                </div>
              )}
            </div>

            {request.required_resources.length > 0 && (
              <div className="pt-3 border-t border-slate-100 space-y-1.5 text-xs">
                <h2 className="font-bold text-slate-900">Reporter-Listed Resources</h2>
                <div className="flex flex-wrap gap-1.5">
                  {request.required_resources.map((res, idx) => (
                    <span
                      key={`${res.name}-${idx}`}
                      className="px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 text-slate-800 text-[11px] font-medium"
                    >
                      {res.name}: {res.quantity} {res.unit}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {request.ai_assisted && (
              <div className="p-3 rounded-xl bg-indigo-50 border border-indigo-200 text-xs text-indigo-900 space-y-1">
                <p className="font-bold flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-indigo-600 shrink-0" />
                  <span>AI-Assisted Draft Metadata Present</span>
                </p>
                <p className="text-[11px]">
                  This request was prefilled with AI intake suggestions on mobile before human
                  confirmation. Officer field verification remains mandatory.
                </p>
              </div>
            )}

            {request.review_flags.length > 0 && (
              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1.5">
                <p className="font-bold">Advisory Anti-Spam &amp; Overlap Signals</p>
                {request.review_flags.map((rf) => (
                  <p key={rf.code} className="text-[11px]">
                    <strong>{rf.label}:</strong> {rf.detail}
                  </p>
                ))}
              </div>
            )}

            {/* Officer Decision Actions */}
            {(request.can_accept || request.can_inquire || request.can_mark_invalid) && (
              <div className="pt-3 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs font-semibold text-slate-700">Officer Decision:</span>
                <NeedRequestReviewActions
                  request={request}
                  branches={context?.accessible_branches || []}
                  defaultBranchId={selectedBranchId}
                  onRefresh={handleRefreshAll}
                  onActionSuccess={(msg) => setActionBanner(msg)}
                  onAcceptedNavigate={(subId) => {
                    router.push(`/officer/submissions/${subId}`);
                  }}
                />
              </div>
            )}
          </section>

          {/* Inquiry & Response Section */}
          {(request.inquiry_message || request.inquiry_response) && (
            <section
              data-testid="need-request-inquiry-section"
              className="bg-white rounded-xl border border-amber-200 p-5 shadow-xs space-y-3 text-xs"
            >
              <div className="flex items-center gap-2 font-bold text-amber-950">
                <HelpCircle className="w-4 h-4 text-amber-600" />
                <h2>Inquiry &amp; Reporter Clarification</h2>
              </div>
              {request.inquiry_message && (
                <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 space-y-1">
                  <p className="font-semibold text-amber-900">
                    Officer Inquiry
                    {request.inquiry_requested_by_organization_name
                      ? ` (${request.inquiry_requested_by_organization_name})`
                      : ''}
                    {request.inquiry_requested_at
                      ? ` · ${formatOfficerDateTime(request.inquiry_requested_at)}`
                      : ''}
                  </p>
                  <p className="text-slate-800 whitespace-pre-wrap">{request.inquiry_message}</p>
                </div>
              )}
              {request.inquiry_response ? (
                <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 space-y-1">
                  <p className="font-semibold text-emerald-900">
                    Reporter Response
                    {request.inquiry_responded_at
                      ? ` · ${formatOfficerDateTime(request.inquiry_responded_at)}`
                      : ''}
                  </p>
                  <p className="text-slate-800 whitespace-pre-wrap">
                    {request.inquiry_response}
                  </p>
                </div>
              ) : (
                <p className="text-[11px] text-slate-500">
                  Awaiting reporter response. You may still accept once sufficient details are
                  verified.
                </p>
              )}
            </section>
          )}

          {/* Evidence Attachments */}
          <section className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-bold text-slate-900 flex items-center gap-1.5">
                <Paperclip className="w-4 h-4 text-teal-600" />
                <span>Private Evidence ({request.evidence_attachments.length})</span>
              </h2>
              <span className="text-[11px] text-slate-500 flex items-center gap-1">
                <Lock className="w-3 h-3" /> Authorized NGO access only
              </span>
            </div>

            {downloadError && (
              <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800">
                {downloadError}
              </div>
            )}

            {request.evidence_attachments.length === 0 ? (
              <p className="text-slate-500 p-3 rounded-lg border border-slate-200 bg-slate-50">
                No private supporting photographs or documents attached.
              </p>
            ) : (
              <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
                {request.evidence_attachments.map((att) => (
                  <div
                    key={att.id}
                    className="p-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-800 truncate">{att.file_name}</p>
                      <p className="text-[11px] text-slate-500">
                        {att.mime_type} · {formatFileSize(att.file_size_bytes)}
                        {att.caption ? ` · ${att.caption}` : ''}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={downloadingId === att.id}
                      onClick={() => void handleDownloadEvidence(att.id, att.file_name)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-[11px] font-semibold shrink-0 disabled:opacity-50"
                    >
                      {downloadingId === att.id ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Download className="w-3 h-3" />
                      )}
                      <span>Download</span>
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Audit Timeline Sidebar */}
        <aside className="lg:col-span-4 bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
            <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
              Request Audit History ({request.audit_history.length})
            </h2>
            <History className="w-4 h-4 text-slate-400" />
          </div>
          {request.audit_history.length === 0 ? (
            <div className="p-5 text-xs text-slate-500 text-center">
              No lifecycle audit entries recorded yet.
            </div>
          ) : (
            <ul className="divide-y divide-slate-100 text-xs">
              {request.audit_history.map((entry) => (
                <li key={entry.id} className="p-3.5 space-y-1">
                  <p className="font-semibold text-slate-900">
                    {formatNeedAuditAction(entry.action)}
                  </p>
                  {entry.reason && (
                    <p className="text-[11px] text-slate-600 break-words">{entry.reason}</p>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-slate-400">
                    <span>
                      {entry.organization_name || entry.actor_role.replace(/_/g, ' ')}
                    </span>
                    <span>{formatOfficerDateTime(entry.created_at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}
