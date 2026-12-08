'use client';

import React, { useContext, useState } from 'react';
import Link from 'next/link';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Loader2,
  MapPin,
  Paperclip,
  Send,
  ShieldCheck,
  Sparkles,
  UserCheck,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedPoolItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  formatCategoryLabel,
  formatNeedDate,
  formatNeedLocation,
  formatUrgencyLabel,
  getUrgencyStyle,
} from '@/components/needs/needs-utils';

export interface ReporterReviewPanelProps {
  items: NeedPoolItem[];
  loading: boolean;
  error: string | null;
  onRefresh: () => Promise<void>;
  onActionSuccess: (message: string) => void;
  onAcceptedNavigate?: (needId: string) => void;
}

type ModalAction =
  | { kind: 'verify'; need: NeedPoolItem }
  | { kind: 'reject'; need: NeedPoolItem }
  | { kind: 'accept'; need: NeedPoolItem }
  | { kind: 'release'; need: NeedPoolItem }
  | null;

export function ReporterReviewPanel({
  items,
  loading,
  error,
  onRefresh,
  onActionSuccess,
  onAcceptedNavigate,
}: ReporterReviewPanelProps) {
  const router = useContext(AppRouterContext);
  const [modalAction, setModalAction] = useState<ModalAction>(null);
  const [noteInput, setNoteInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const openModal = (action: ModalAction) => {
    setModalAction(action);
    setNoteInput('');
    setModalError(null);
  };

  const handleConfirmAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!modalAction) return;
    const trimmed = noteInput.trim();
    if ((modalAction.kind === 'reject' || modalAction.kind === 'release') && trimmed.length < 5) {
      setModalError('Please enter a clear reason (at least 5 characters).');
      return;
    }

    setBusy(true);
    setModalError(null);
    try {
      if (modalAction.kind === 'verify') {
        await apiClient.needs.verify(modalAction.need.id, {
          decision: 'verify',
          notes: trimmed || null,
        });
        onActionSuccess(
          `Verified "${modalAction.need.title}" as legitimate. Operational responsibility remains unclaimed until an NGO accepts or releases it to the Verified Needs Pool.`
        );
      } else if (modalAction.kind === 'reject') {
        await apiClient.needs.verify(modalAction.need.id, {
          decision: 'reject',
          reason: trimmed,
        });
        onActionSuccess(
          `Rejected "${modalAction.need.title}". It will not enter the Verified Needs Pool.`
        );
      } else if (modalAction.kind === 'accept') {
        const acceptedNeed = await apiClient.needs.accept(modalAction.need.id, {
          notes: trimmed || null,
        });
        const acceptedId = acceptedNeed?.id || modalAction.need.id;
        onActionSuccess(
          `Accepted exclusive operational responsibility for "${modalAction.need.title}". Opening operational view...`
        );
        setModalAction(null);
        setNoteInput('');
        await onRefresh();
        if (onAcceptedNavigate) {
          onAcceptedNavigate(acceptedId);
        } else {
          router?.push(`/needs/${acceptedId}`);
        }
        return;
      } else if (modalAction.kind === 'release') {
        await apiClient.needs.release(modalAction.need.id, {
          reason: trimmed,
        });
        onActionSuccess(
          `Released "${modalAction.need.title}" into the Verified Needs Pool for other eligible NGOs.`
        );
      }
      setModalAction(null);
      setNoteInput('');
      await onRefresh();
    } catch (err) {
      setModalError(
        getSafeUserErrorMessage(
          err,
          'Could not complete action. Another NGO may have already updated this submission.'
        )
      );
      // Refresh queue on conflict so occupancy state updates immediately
      await onRefresh();
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div
        role="status"
        data-testid="reporter-queue-loading"
        className="bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center text-center space-y-3"
      >
        <Loader2 className="w-7 h-7 text-teal-600 animate-spin" />
        <p className="text-sm font-semibold text-slate-800">
          Loading Independent Field Reporter Submissions...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div
        role="alert"
        data-testid="reporter-queue-error"
        className="bg-rose-50 rounded-2xl border border-rose-200 p-5 text-xs text-rose-900 flex items-center justify-between gap-3"
      >
        <span>{error}</span>
        <button
          type="button"
          onClick={() => void onRefresh()}
          className="px-3 py-1.5 rounded-lg bg-white border border-rose-300 font-semibold text-rose-800"
        >
          Retry
        </button>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div
        data-testid="reporter-queue-empty"
        className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-2"
      >
        <ShieldCheck className="w-8 h-8 text-slate-400 mx-auto" />
        <h2 className="text-base font-bold text-slate-900">
          No Independent Reporter Submissions Pending
        </h2>
        <p className="text-xs text-slate-500 max-w-md mx-auto">
          Field reports submitted by Independent Field Reporters or Independent Social Workers
          routed to your NGO or distributed to all eligible NGOs will appear here for verification.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4" data-testid="reporter-queue-list">
      <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-3.5 text-xs text-sky-900">
        <strong>Verification &amp; Ownership Policy:</strong> Independent Field Reporter
        submissions require NGO legitimacy verification before becoming operational. Verification is
        separate from accepting operational responsibility—the first verified NGO to accept becomes
        the sole active operational owner.
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {items.map((need) => {
          const ver = need.verification_status ?? 'unverified';
          const verBadgeStyle =
            ver === 'verified'
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : ver === 'rejected'
                ? 'bg-rose-50 text-rose-800 border-rose-200'
                : 'bg-amber-50 text-amber-900 border-amber-200';
          const verLabel =
            ver === 'verified'
              ? 'Verified Legitimate'
              : ver === 'rejected'
                ? 'Rejected'
                : ver === 'under_verification'
                  ? 'Under Verification'
                  : 'Unverified — Needs Review';

          const occBadgeStyle = need.claimed_by_my_organization
            ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
            : need.is_occupied_by_other_ngo
              ? 'bg-slate-100 text-slate-700 border-slate-300'
              : need.occupancy_status === 'released_to_pool'
                ? 'bg-teal-50 text-teal-800 border-teal-200'
                : 'bg-white text-slate-700 border-slate-200';

          return (
            <article
              key={need.id}
              data-testid={`reporter-submission-card-${need.id}`}
              className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between gap-4"
            >
              <div className="space-y-3">
                {/* Provenance, Verification & Occupancy Badges */}
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-indigo-800 border border-indigo-200">
                    <UserCheck className="w-3 h-3" />
                    <span>{need.source_label || 'Independent Field Reporter'}</span>
                  </span>
                  <span
                    data-testid={`reporter-ver-badge-${need.id}`}
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${verBadgeStyle}`}
                  >
                    {verLabel}
                  </span>
                  <span
                    data-testid={`reporter-occ-badge-${need.id}`}
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${occBadgeStyle}`}
                  >
                    {need.occupancy_label || 'Pending Review'}
                  </span>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${getUrgencyStyle(
                      need.urgency
                    )}`}
                  >
                    {formatUrgencyLabel(need.urgency)}
                  </span>
                  {need.ai_assisted && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-teal-50 text-teal-800 border border-teal-200">
                      <Sparkles className="w-3 h-3" /> AI-Assisted Draft
                    </span>
                  )}
                </div>

                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    <Link href={`/needs/${need.id}`} className="hover:text-teal-700">
                      {need.title}
                    </Link>
                  </h2>
                  <p className="text-xs text-slate-600 mt-1 line-clamp-3 leading-relaxed">
                    {need.description}
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs text-slate-600 bg-slate-50 rounded-xl p-3 border border-slate-100">
                  <div className="flex items-start gap-1.5">
                    <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                    <div>
                      <p>{formatNeedLocation(need)}</p>
                      {need.geo_latitude != null && need.geo_longitude != null && (
                        <p className="text-[11px] text-slate-500">
                          GPS: {need.geo_latitude.toFixed(5)}, {need.geo_longitude.toFixed(5)}
                          {need.geo_accuracy_meters != null
                            ? ` (±${Math.round(need.geo_accuracy_meters)}m)`
                            : ''}
                        </p>
                      )}
                    </div>
                  </div>
                  <div className="space-y-1 text-[11px]">
                    <p>
                      <strong>Routing:</strong>{' '}
                      {need.distribution_mode === 'specific_ngo'
                        ? 'Submitted Directly to Your NGO'
                        : 'Distributed to All Eligible NGOs'}
                    </p>
                    <p>
                      <strong>Category:</strong> {formatCategoryLabel(need.category)} · Submitted{' '}
                      {formatNeedDate(need.created_at)}
                    </p>
                    <p className="flex items-center gap-1">
                      <Paperclip className="w-3 h-3 text-slate-400" />
                      <span>
                        {need.evidence_count ?? 0} private evidence file
                        {(need.evidence_count ?? 0) === 1 ? '' : 's'}
                      </span>
                    </p>
                  </div>
                </div>

                {/* Advisory Review Flags (Non-Accusatory Signals for Human Reviewers) */}
                {need.review_flags && need.review_flags.length > 0 && (
                  <div
                    data-testid={`reporter-review-flags-${need.id}`}
                    className="rounded-xl border border-amber-200 bg-amber-50/80 p-3 space-y-1 text-[11px] text-amber-900"
                  >
                    <p className="font-bold flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-700" />
                      <span>Advisory Review Signals (Human Verification Required)</span>
                    </p>
                    {need.review_flags.map((flag, idx) => (
                      <p key={`${need.id}-flag-${idx}`}>
                        <strong>{flag.label}:</strong> {flag.detail}
                      </p>
                    ))}
                  </div>
                )}

                {need.rejection_reason && (
                  <p className="text-xs text-rose-800 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
                    <strong>Rejection reason:</strong> {need.rejection_reason}
                  </p>
                )}
              </div>

              {/* Permission-Checked Separate Actions */}
              <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                <Link
                  href={`/needs/${need.id}`}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 hover:text-teal-700"
                >
                  <span>Inspect Evidence &amp; Audit</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>

                <div className="flex flex-wrap items-center gap-2">
                  {need.can_verify && (
                    <>
                      <button
                        type="button"
                        data-testid={`verify-need-btn-${need.id}`}
                        onClick={() => openModal({ kind: 'verify', need })}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Verify Legitimacy</span>
                      </button>
                      <button
                        type="button"
                        data-testid={`reject-need-btn-${need.id}`}
                        onClick={() => openModal({ kind: 'reject', need })}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Reject</span>
                      </button>
                    </>
                  )}

                  {need.can_accept_responsibility && (
                    <button
                      type="button"
                      data-testid={`accept-need-btn-${need.id}`}
                      onClick={() => openModal({ kind: 'accept', need })}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                    >
                      <ClipboardCheck className="w-3.5 h-3.5" />
                      <span>Accept Responsibility</span>
                    </button>
                  )}

                  {need.can_release_to_pool && (
                    <button
                      type="button"
                      data-testid={`release-need-btn-${need.id}`}
                      onClick={() => openModal({ kind: 'release', need })}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold"
                    >
                      <Send className="w-3.5 h-3.5" />
                      <span>
                        {need.claimed_by_my_organization
                          ? 'Release to Verified Pool'
                          : 'Decline & Release to Pool'}
                      </span>
                    </button>
                  )}
                </div>
              </div>
            </article>
          );
        })}
      </div>

      {/* Action Confirmation Modal */}
      {modalAction && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="reporter-action-modal"
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-lg overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  {modalAction.kind === 'verify'
                    ? 'Verify Claim Legitimacy'
                    : modalAction.kind === 'reject'
                      ? 'Reject Submission'
                      : modalAction.kind === 'accept'
                        ? 'Accept Operational Responsibility'
                        : 'Release Verified Need to Pool'}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 truncate max-w-sm">
                  {modalAction.need.title}
                </p>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setModalAction(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleConfirmAction} className="p-6 space-y-4">
              <p className="text-xs text-slate-600 leading-relaxed">
                {modalAction.kind === 'verify'
                  ? 'Confirm that your NGO reviewed this Independent Field Reporter submission and verified it as legitimate. This does NOT automatically assign operational responsibility—you can Accept Responsibility or Release to Verified Pool afterwards.'
                  : modalAction.kind === 'reject'
                    ? 'Provide a clear factual reason for rejecting this submission. Rejected claims never appear in the Verified Needs Pool and remain recorded in the immutable audit log.'
                    : modalAction.kind === 'accept'
                      ? 'Accepting responsibility atomically assigns your NGO as the sole active operational owner for this verified need and adds it to My Active Needs.'
                      : 'Releasing this verified need publishes it into the Verified Needs Pool so another eligible NGO can take operational responsibility.'}
              </p>

              {modalError && (
                <div
                  role="alert"
                  data-testid="reporter-action-modal-error"
                  className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800"
                >
                  {modalError}
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {modalAction.kind === 'reject' || modalAction.kind === 'release'
                    ? 'Reason (required, min 5 characters)'
                    : 'Notes (optional)'}
                </label>
                <textarea
                  rows={3}
                  value={noteInput}
                  onChange={(e) => setNoteInput(e.target.value)}
                  data-testid="reporter-action-notes-input"
                  placeholder={
                    modalAction.kind === 'reject'
                      ? 'Explain why the report could not be verified...'
                      : modalAction.kind === 'release'
                        ? 'e.g. Verified legitimate, releasing to verified pool due to stock constraints...'
                        : 'Optional operational or verification notes...'
                  }
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalAction(null)}
                  disabled={busy}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  data-testid="reporter-action-confirm-btn"
                  className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-white text-xs font-semibold disabled:opacity-50 ${
                    modalAction.kind === 'reject'
                      ? 'bg-rose-600 hover:bg-rose-700'
                      : 'bg-teal-600 hover:bg-teal-700'
                  }`}
                >
                  {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  <span>
                    {modalAction.kind === 'verify'
                      ? 'Confirm Verification'
                      : modalAction.kind === 'reject'
                        ? 'Confirm Rejection'
                        : modalAction.kind === 'accept'
                          ? 'Accept Responsibility'
                          : 'Release to Verified Pool'}
                  </span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
