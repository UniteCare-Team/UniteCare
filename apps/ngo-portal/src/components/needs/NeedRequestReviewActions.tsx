'use client';

import React, { useContext, useState } from 'react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Loader2,
  X,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type OfficerBranchOption,
  type OfficerNeedRequestListItem,
  type ReporterInvalidCategory,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

const INVALID_CATEGORY_OPTIONS: Array<{ value: ReporterInvalidCategory; label: string }> = [
  { value: 'fraudulent', label: 'Fraudulent / False Identity Claim' },
  { value: 'fabricated', label: 'Fabricated / Contradicted by Field Evidence' },
  { value: 'spam', label: 'Spam or Automated Noise' },
  { value: 'duplicate', label: 'Already Covered / Duplicate Report' },
  { value: 'insufficient_info', label: 'Insufficient Verifiable Information' },
  { value: 'outside_scope', label: 'Outside Relief Mandate / Geographic Scope' },
  { value: 'other', label: 'Other Invalid Reason' },
];

export interface NeedRequestReviewActionsProps {
  request: OfficerNeedRequestListItem;
  branches?: OfficerBranchOption[];
  defaultBranchId?: string;
  onRefresh: () => Promise<void>;
  onActionSuccess?: (message: string) => void;
  onAcceptedNavigate?: (fieldSubmissionId: string) => void;
  compact?: boolean;
}

type ModalKind = 'accept' | 'inquire' | 'invalid' | null;

export function NeedRequestReviewActions({
  request,
  branches = [],
  defaultBranchId = '',
  onRefresh,
  onActionSuccess,
  onAcceptedNavigate,
  compact = false,
}: NeedRequestReviewActionsProps) {
  const router = useContext(AppRouterContext);
  const [modalKind, setModalKind] = useState<ModalKind>(null);
  const [notesOrReason, setNotesOrReason] = useState('');
  const [selectedBranchId, setSelectedBranchId] = useState(defaultBranchId);
  const [invalidCategory, setInvalidCategory] =
    useState<ReporterInvalidCategory>('insufficient_info');
  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);

  const openModal = (kind: ModalKind) => {
    setModalKind(kind);
    setNotesOrReason('');
    setSelectedBranchId(defaultBranchId || (branches.length === 1 ? branches[0].id : ''));
    setInvalidCategory('insufficient_info');
    setModalError(null);
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!modalKind) return;

    const trimmed = notesOrReason.trim();
    if ((modalKind === 'inquire' || modalKind === 'invalid') && trimmed.length < 5) {
      setModalError('Please enter a clear explanation (at least 5 characters).');
      return;
    }

    setBusy(true);
    setModalError(null);
    try {
      if (modalKind === 'accept') {
        const res = await apiClient.needsOfficer.acceptRequest(request.id, {
          branch_id: selectedBranchId || null,
          notes: trimmed || null,
        });
        const submissionId =
          res.field_submission_id || res.field_submission?.id || '';
        setModalKind(null);
        setNotesOrReason('');
        onActionSuccess?.(
          `Accepted "${request.title}" into Field Submissions. Opening the Field Submission workspace...`
        );
        if (submissionId) {
          if (onAcceptedNavigate) {
            onAcceptedNavigate(submissionId);
          } else {
            router?.push(`/officer/submissions/${submissionId}`);
          }
          return;
        }
        await onRefresh();
        return;
      }

      if (modalKind === 'inquire') {
        await apiClient.needsOfficer.inquireRequest(request.id, {
          message: trimmed,
        });
        setModalKind(null);
        setNotesOrReason('');
        onActionSuccess?.(
          `Inquiry sent to reporter for "${request.title}". The request stays open for clarification and future acceptance.`
        );
        await onRefresh();
        return;
      }

      if (modalKind === 'invalid') {
        await apiClient.needsOfficer.markRequestInvalid(request.id, {
          invalid_category: invalidCategory,
          reason: trimmed,
        });
        setModalKind(null);
        setNotesOrReason('');
        onActionSuccess?.(
          `Marked "${request.title}" invalid. Original record and audit trail are preserved; it will not enter the Verified Needs Pool or Active Needs.`
        );
        await onRefresh();
      }
    } catch (err) {
      setModalError(
        getSafeUserErrorMessage(
          err,
          'Unable to complete request action. Another NGO or officer may have already updated this request.'
        )
      );
      await onRefresh();
    } finally {
      setBusy(false);
    }
  };

  if (!request.can_accept && !request.can_inquire && !request.can_mark_invalid) {
    return null;
  }

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        {request.can_accept && (
          <button
            type="button"
            data-testid={`accept-need-request-btn-${request.id}`}
            onClick={() => openModal('accept')}
            className={`inline-flex items-center gap-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold shadow-xs transition-colors ${
              compact ? 'px-3 py-1.5 text-xs' : 'px-4 py-2 text-xs'
            }`}
          >
            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
            <span>Accept Request</span>
          </button>
        )}
        {request.can_inquire && (
          <button
            type="button"
            data-testid={`inquire-need-request-btn-${request.id}`}
            onClick={() => openModal('inquire')}
            className={`inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 font-semibold transition-colors ${
              compact ? 'px-3 py-1.5 text-xs' : 'px-3.5 py-2 text-xs'
            }`}
          >
            <HelpCircle className="w-3.5 h-3.5 shrink-0" />
            <span>Request Inquiry</span>
          </button>
        )}
        {request.can_mark_invalid && (
          <button
            type="button"
            data-testid={`invalid-need-request-btn-${request.id}`}
            onClick={() => openModal('invalid')}
            className={`inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 font-semibold transition-colors ${
              compact ? 'px-3 py-1.5 text-xs' : 'px-3.5 py-2 text-xs'
            }`}
          >
            <XCircle className="w-3.5 h-3.5 shrink-0" />
            <span>Mark Invalid</span>
          </button>
        )}
      </div>

      {modalKind && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="need-request-action-modal"
          className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl w-full max-w-lg overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
              <div className="min-w-0">
                <h2 className="text-base font-bold text-slate-900 truncate">
                  {modalKind === 'accept'
                    ? 'Accept Need Request into Field Workflow'
                    : modalKind === 'inquire'
                      ? 'Request Inquiry from Reporter'
                      : 'Mark Request Invalid'}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 truncate">{request.title}</p>
              </div>
              <button
                type="button"
                onClick={() => setModalKind(null)}
                aria-label="Close modal"
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleConfirm} className="p-5 space-y-4 text-xs">
              {modalKind === 'accept' && (
                <div className="p-3 rounded-xl bg-teal-50 border border-teal-200 text-teal-900 leading-relaxed">
                  Accepting claims exclusive NGO responsibility and creates a Field Submission
                  record prepopulated from this reporter request. It does{' '}
                  <strong>not</strong> publish directly to Active Needs until verification,
                  assessment grouping, draft preparation, and human approval complete.
                </div>
              )}

              {modalKind === 'inquire' && (
                <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 leading-relaxed">
                  Ask the independent reporter for clarification before deciding. The request
                  stays open in Need Requests and can be accepted once answered.
                </div>
              )}

              {modalKind === 'invalid' && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-900 leading-relaxed flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-rose-600" />
                  <span>
                    Marking this submission invalid prevents it from entering the Verified Needs
                    Pool or Active Needs while keeping the original report and audit record for
                    compliance oversight.
                  </span>
                </div>
              )}

              {modalKind === 'accept' && branches.length > 0 && (
                <div>
                  <label
                    htmlFor="need-request-branch-select"
                    className="block font-semibold text-slate-700 mb-1"
                  >
                    Assign Branch Scope
                  </label>
                  <select
                    id="need-request-branch-select"
                    value={selectedBranchId}
                    onChange={(e) => setSelectedBranchId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-slate-800"
                  >
                    {branches.length > 1 && <option value="">Organization HQ / Auto</option>}
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name} {b.is_headquarters ? '(HQ)' : ''} — {b.city}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {modalKind === 'invalid' && (
                <div>
                  <label
                    htmlFor="need-request-invalid-category"
                    className="block font-semibold text-slate-700 mb-1"
                  >
                    Invalidation Category *
                  </label>
                  <select
                    id="need-request-invalid-category"
                    data-testid="need-request-invalid-category-select"
                    value={invalidCategory}
                    onChange={(e) =>
                      setInvalidCategory(e.target.value as ReporterInvalidCategory)
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-slate-800"
                  >
                    {INVALID_CATEGORY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label
                  htmlFor="need-request-action-notes"
                  className="block font-semibold text-slate-700 mb-1"
                >
                  {modalKind === 'accept'
                    ? 'Initial Intake Notes (Optional)'
                    : modalKind === 'inquire'
                      ? 'Inquiry Message to Reporter *'
                      : 'Invalidation Reason *'}
                </label>
                <textarea
                  id="need-request-action-notes"
                  data-testid="need-request-action-notes-input"
                  rows={3}
                  value={notesOrReason}
                  onChange={(e) => setNotesOrReason(e.target.value)}
                  placeholder={
                    modalKind === 'accept'
                      ? 'Optional handoff instructions for the assigned field team...'
                      : modalKind === 'inquire'
                        ? 'Specify missing details, landmark confirmation, or quantity clarification needed...'
                        : 'State clear factual reason for marking this request invalid...'
                  }
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              {modalError && (
                <div
                  role="alert"
                  data-testid="need-request-modal-error"
                  className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 font-medium"
                >
                  {modalError}
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setModalKind(null)}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-slate-700 font-semibold hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  data-testid="need-request-confirm-btn"
                  className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-white font-semibold disabled:opacity-50 ${
                    modalKind === 'invalid'
                      ? 'bg-rose-600 hover:bg-rose-700'
                      : modalKind === 'inquire'
                        ? 'bg-amber-600 hover:bg-amber-700'
                        : 'bg-teal-600 hover:bg-teal-700'
                  }`}
                >
                  {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  <span>
                    {modalKind === 'accept'
                      ? 'Accept & Open Field Submission'
                      : modalKind === 'inquire'
                        ? 'Send Inquiry'
                        : 'Confirm Invalid'}
                  </span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
