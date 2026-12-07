'use client';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  Loader2,
  Maximize2,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import type {
  BackgroundCheckStatus,
  BinaryDocumentResponse,
  Branch,
  GovernmentIDVerificationStatus,
  VolunteerApplicationDetailDTO,
  VolunteerApplicationSummaryDTO,
} from '@unitecare/api-client';
import {
  ForbiddenError,
  NotFoundError,
  UnauthorizedError,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  DocumentPreviewModal,
  formatFileSize,
  resolveSafePreviewFormat,
} from '@/components/volunteers/DocumentUploadPreview';

interface VolunteerApplicationsTabProps {
  organizationId: string;
  branches: Branch[];
  onChanged: () => void;
}

type PreviewTarget =
  | {
      kind: 'gov_id';
      applicationId: string;
      side: 'front' | 'back';
      fileName: string;
      mimeType: string;
      label: string;
    }
  | {
      kind: 'supporting';
      applicationId: string;
      documentId: string;
      fileName: string;
      mimeType: string;
      label: string;
    };

const APP_STATUS_BADGE: Record<string, string> = {
  submitted: 'bg-sky-100 text-sky-800',
  under_review: 'bg-amber-100 text-amber-800',
  additional_info_requested: 'bg-purple-100 text-purple-800',
  resubmitted: 'bg-indigo-100 text-indigo-800',
  approved: 'bg-emerald-100 text-emerald-800',
  rejected: 'bg-rose-100 text-rose-800',
  withdrawn: 'bg-slate-200 text-slate-700',
};

const GOV_ID_STATUS_BADGE: Record<string, string> = {
  pending: 'bg-amber-100 text-amber-800',
  approved: 'bg-emerald-100 text-emerald-800',
  rejected: 'bg-rose-100 text-rose-800',
  correction_requested: 'bg-purple-100 text-purple-800',
};

const GOV_ID_TYPE_LABELS: Record<string, string> = {
  masked_aadhaar: 'Masked Aadhaar',
  pan_card: 'PAN Card',
  voter_id: 'Voter ID (EPIC)',
  driving_license: 'Driving License',
  passport: 'Passport',
  other_govt_id: 'Other Government ID',
};

function mimeToExt(mimeType: string | null | undefined): string {
  const norm = (mimeType || '').split(';')[0].trim().toLowerCase();
  if (norm === 'application/pdf' || norm === 'application/x-pdf') return '.pdf';
  if (norm === 'image/png' || norm === 'image/x-png') return '.png';
  if (norm === 'image/jpeg' || norm === 'image/jpg' || norm === 'image/pjpeg') return '.jpg';
  return '';
}

function formatDocErrorMessage(err: unknown): string {
  if (err instanceof UnauthorizedError) {
    return 'Your session has expired or is invalid. Please sign in again to view private documents.';
  }
  if (err instanceof ForbiddenError) {
    return getSafeUserErrorMessage(
      err,
      'Access denied: you do not have permission to view this application document.'
    );
  }
  if (err instanceof NotFoundError) {
    return getSafeUserErrorMessage(
      err,
      'Document file could not be found in private storage.'
    );
  }
  return getSafeUserErrorMessage(
    err,
    'Unable to decrypt or load this document right now. Please retry or download.'
  );
}

function formatDateDisplay(rawDate: string | null | undefined): string {
  if (!rawDate) return '—';
  const parsed = new Date(`${rawDate}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return rawDate;
  return parsed.toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

export function VolunteerApplicationsTab({
  organizationId,
  branches,
  onChanged,
}: VolunteerApplicationsTabProps) {
  const [items, setItems] = useState<VolunteerApplicationSummaryDTO[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [branchFilter, setBranchFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const [selectedDetail, setSelectedDetail] = useState<VolunteerApplicationDetailDTO | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [reviewReason, setReviewReason] = useState('');
  const [reviewBranchId, setReviewBranchId] = useState('');
  const [bgStatus, setBgStatus] = useState<BackgroundCheckStatus>('not_started');
  const [bgNotes, setBgNotes] = useState('');
  const [govIdNotes, setGovIdNotes] = useState('');
  const [actionBusy, setActionBusy] = useState(false);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [inlineImgFailed, setInlineImgFailed] = useState(false);

  // Authorized document preview state (shared between inline comparison inspector & full-screen modal)
  const [previewState, setPreviewState] = useState<{
    target: PreviewTarget | null;
    modalOpen: boolean;
    fileName: string;
    mimeType: string;
    url: string | null;
    loading: boolean;
    error: string | null;
  }>({
    target: null,
    modalOpen: false,
    fileName: '',
    mimeType: '',
    url: null,
    loading: false,
    error: null,
  });

  const previewUrlRef = useRef<string | null>(null);
  const previewAbortRef = useRef<AbortController | null>(null);

  const revokePreviewUrl = useCallback(() => {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = null;
    }
  }, []);

  const clearPreviewState = useCallback(() => {
    if (previewAbortRef.current) {
      previewAbortRef.current.abort();
      previewAbortRef.current = null;
    }
    revokePreviewUrl();
    setInlineImgFailed(false);
    setPreviewState({
      target: null,
      modalOpen: false,
      fileName: '',
      mimeType: '',
      url: null,
      loading: false,
      error: null,
    });
  }, [revokePreviewUrl]);

  useEffect(() => {
    return () => {
      if (previewAbortRef.current) {
        previewAbortRef.current.abort();
      }
      revokePreviewUrl();
    };
  }, [revokePreviewUrl]);

  const loadList = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.volunteers.listOrgApplications(organizationId, {
        search: search || undefined,
        status: statusFilter !== 'all' ? statusFilter : undefined,
        branch_id: branchFilter !== 'all' ? branchFilter : undefined,
        page,
        page_size: 20,
      });
      setItems(res.items || []);
      setTotal(res.total || 0);
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Failed to load volunteer applications.'));
    } finally {
      setLoading(false);
    }
  }, [organizationId, search, statusFilter, branchFilter, page]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const openDetail = async (appId: string) => {
    clearPreviewState();
    setLoadingDetail(true);
    setError(null);
    setBanner(null);
    setReviewReason('');
    setGovIdNotes('');
    try {
      const detail = await apiClient.volunteers.getOrgApplication(organizationId, appId);
      setSelectedDetail(detail);
      setReviewBranchId(detail.branch_id || '');
      setBgStatus(detail.background_check_status);
      setBgNotes(detail.background_check_notes || '');
      setGovIdNotes(detail.government_id_metadata?.review_notes || '');
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Failed to load application details.'));
    } finally {
      setLoadingDetail(false);
    }
  };

  const fetchTargetBinary = useCallback(
    async (
      target: PreviewTarget,
      options: { download?: boolean; signal?: AbortSignal }
    ): Promise<BinaryDocumentResponse> => {
      if (target.kind === 'gov_id') {
        return apiClient.volunteers.fetchOrgGovIdFile(
          organizationId,
          target.applicationId,
          target.side,
          options
        );
      }
      return apiClient.volunteers.fetchOrgDocumentFile(
        organizationId,
        target.applicationId,
        target.documentId,
        options
      );
    },
    [organizationId]
  );

  const openAuthorizedPreview = useCallback(
    async (target: PreviewTarget, openModal = false) => {
      if (previewAbortRef.current) {
        previewAbortRef.current.abort();
      }
      revokePreviewUrl();
      setInlineImgFailed(false);

      const controller = new AbortController();
      previewAbortRef.current = controller;

      setPreviewState({
        target,
        modalOpen: openModal,
        fileName: target.fileName,
        mimeType: target.mimeType,
        url: null,
        loading: true,
        error: null,
      });

      try {
        const res = await fetchTargetBinary(target, { signal: controller.signal });
        if (controller.signal.aborted) return;

        const resolvedName = res.fileName || target.fileName;
        const { resolvedMime } = resolveSafePreviewFormat(
          res.contentType || res.blob.type || target.mimeType,
          resolvedName
        );
        const typedBlob =
          res.blob.type === resolvedMime
            ? res.blob
            : new Blob([res.blob], { type: resolvedMime });
        const objUrl = URL.createObjectURL(typedBlob);
        previewUrlRef.current = objUrl;

        setPreviewState((prev) => ({
          ...prev,
          target,
          fileName: resolvedName,
          mimeType: resolvedMime,
          url: objUrl,
          loading: false,
          error: null,
        }));
      } catch (err: unknown) {
        if (controller.signal.aborted || (err instanceof Error && err.name === 'AbortError')) {
          return;
        }
        setPreviewState((prev) => ({
          ...prev,
          target,
          url: null,
          loading: false,
          error: formatDocErrorMessage(err),
        }));
      }
    },
    [fetchTargetBinary, revokePreviewUrl]
  );

  const handleSecureDownload = useCallback(
    async (target: PreviewTarget) => {
      const key =
        target.kind === 'gov_id' ? `gov-${target.side}` : `doc-${target.documentId}`;
      setDownloadingKey(key);
      setError(null);
      try {
        const res = await fetchTargetBinary(target, { download: true });
        const resolvedName = res.fileName || target.fileName;
        const { resolvedMime } = resolveSafePreviewFormat(
          res.contentType || res.blob.type || target.mimeType,
          resolvedName
        );
        const typedBlob =
          res.blob.type === resolvedMime
            ? res.blob
            : new Blob([res.blob], { type: resolvedMime });
        const blobUrl = URL.createObjectURL(typedBlob);
        const anchor = document.createElement('a');
        anchor.href = blobUrl;
        anchor.download = resolvedName;
        anchor.rel = 'noopener noreferrer';
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
      } catch (err: unknown) {
        setError(formatDocErrorMessage(err));
      } finally {
        setDownloadingKey(null);
      }
    },
    [fetchTargetBinary]
  );

  const handleGovIdVerification = async (decision: GovernmentIDVerificationStatus) => {
    if (!selectedDetail) return;
    if (
      (decision === 'rejected' || decision === 'correction_requested') &&
      govIdNotes.trim().length < 3
    ) {
      setError('Please enter reviewer notes (at least 3 characters) when rejecting or requesting ID re-upload.');
      return;
    }
    setActionBusy(true);
    setError(null);
    setBanner(null);
    try {
      const updatedGov = await apiClient.volunteers.reviewOrgGovId(
        organizationId,
        selectedDetail.id,
        {
          decision,
          notes: govIdNotes.trim() || undefined,
        }
      );
      setSelectedDetail((prev) =>
        prev
          ? {
              ...prev,
              gov_id_status: updatedGov.verification_status,
              government_id_metadata: updatedGov,
            }
          : prev
      );
      setBanner(`Government ID verification updated to ${updatedGov.verification_status.replace(/_/g, ' ')}.`);
      await loadList();
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Unable to record Government ID verification decision.'));
    } finally {
      setActionBusy(false);
    }
  };

  const handleReviewDecision = async (
    decision: 'under_review' | 'additional_info_requested' | 'approved' | 'rejected'
  ) => {
    if (!selectedDetail) return;
    if (
      (decision === 'additional_info_requested' || decision === 'rejected') &&
      reviewReason.trim().length < 3
    ) {
      setError('Please enter a clear reason (at least 3 characters) before submitting.');
      return;
    }
    setActionBusy(true);
    setError(null);
    setBanner(null);
    try {
      const updated = await apiClient.volunteers.reviewOrgApplication(
        organizationId,
        selectedDetail.id,
        {
          decision,
          branch_id: reviewBranchId || null,
          reason: reviewReason.trim() || null,
        }
      );
      setSelectedDetail(updated);
      setReviewReason('');
      setBanner(
        decision === 'approved'
          ? `Approved ${updated.full_name} — Member ID: ${updated.member_code || 'Assigned'}.`
          : `Application ${updated.application_code} updated to ${updated.status.replace(/_/g, ' ')}.`
      );
      await loadList();
      onChanged();
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Unable to process application decision.'));
    } finally {
      setActionBusy(false);
    }
  };

  const handleUpdateBgCheck = async () => {
    if (!selectedDetail) return;
    setActionBusy(true);
    setError(null);
    try {
      const updated = await apiClient.volunteers.updateBackgroundCheck(
        organizationId,
        selectedDetail.id,
        { status: bgStatus, notes: bgNotes.trim() || null }
      );
      setSelectedDetail(updated);
      setBanner(`Background check status updated to ${updated.background_check_status}.`);
      await loadList();
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Unable to update background check status.'));
    } finally {
      setActionBusy(false);
    }
  };

  const govMeta = selectedDetail?.government_id_metadata ?? null;
  const govFrontTarget: PreviewTarget | null =
    selectedDetail && govMeta
      ? {
          kind: 'gov_id',
          applicationId: selectedDetail.id,
          side: 'front',
          fileName: `GovID-${govMeta.document_type}-front${mimeToExt(govMeta.front_mime_type)}`,
          mimeType: govMeta.front_mime_type,
          label: `Government ID Front (${GOV_ID_TYPE_LABELS[govMeta.document_type] || govMeta.document_type})`,
        }
      : null;

  const govBackTarget: PreviewTarget | null =
    selectedDetail && govMeta && govMeta.has_back_side
      ? {
          kind: 'gov_id',
          applicationId: selectedDetail.id,
          side: 'back',
          fileName: `GovID-${govMeta.document_type}-back${mimeToExt(govMeta.back_mime_type)}`,
          mimeType: govMeta.back_mime_type || 'image/jpeg',
          label: `Government ID Back (${GOV_ID_TYPE_LABELS[govMeta.document_type] || govMeta.document_type})`,
        }
      : null;

  const inlineFormat = resolveSafePreviewFormat(previewState.mimeType, previewState.fileName);

  const comparisonHeaderNode = selectedDetail ? (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
      <span>
        Entered Name: <strong className="text-white">{selectedDetail.full_name}</strong>
      </span>
      <span>
        Date of Birth:{' '}
        <strong className="text-white">
          {formatDateDisplay(selectedDetail.date_of_birth)} ({selectedDetail.calculated_age} yrs)
        </strong>
      </span>
      {govMeta && (
        <span>
          Gov ID:{' '}
          <strong className="text-white">
            {GOV_ID_TYPE_LABELS[govMeta.document_type] || govMeta.document_type}
          </strong>{' '}
          ({govMeta.document_number_masked || 'Number not provided'})
        </span>
      )}
    </div>
  ) : null;

  return (
    <div className="space-y-4">
      {banner && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
          {banner}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800"
        >
          {error}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <input
          type="search"
          placeholder="Search name, phone, district, or code..."
          value={search}
          onChange={(e) => {
            setPage(1);
            setSearch(e.target.value);
          }}
          className="px-3 py-2 border border-slate-300 rounded-lg text-sm w-64"
        />
        <select
          value={statusFilter}
          onChange={(e) => {
            setPage(1);
            setStatusFilter(e.target.value);
          }}
          className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
        >
          <option value="all">All Statuses</option>
          <option value="submitted">Submitted</option>
          <option value="under_review">Under Review</option>
          <option value="additional_info_requested">Info Requested</option>
          <option value="resubmitted">Resubmitted</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </select>
        <select
          value={branchFilter}
          onChange={(e) => {
            setPage(1);
            setBranchFilter(e.target.value);
          }}
          className="px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
        >
          <option value="all">All Branches</option>
          {branches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>
      </div>

      {/* Applications Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Ref Code</th>
              <th className="px-4 py-3">Applicant</th>
              <th className="px-4 py-3">Location</th>
              <th className="px-4 py-3">BG Check</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  Loading volunteer applications...
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                  No volunteer applications found matching your filters.
                </td>
              </tr>
            ) : (
              items.map((app) => (
                <tr key={app.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-teal-700">
                    {app.application_code}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">
                      {app.full_name}{' '}
                      {app.is_minor && (
                        <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-bold">
                          UNDER 18
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500">
                      {app.primary_phone} • {app.calculated_age} yrs
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {app.city_locality}, {app.district}
                  </td>
                  <td className="px-4 py-3 text-xs capitalize text-slate-600">
                    {app.background_check_status.replace(/_/g, ' ')}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-xs font-semibold capitalize ${
                        APP_STATUS_BADGE[app.status] || 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {app.status.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => void openDetail(app.id)}
                      className="px-3 py-1.5 rounded-lg bg-teal-50 hover:bg-teal-100 text-teal-800 text-xs font-semibold"
                    >
                      Review
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {total > 20 && (
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>
            Showing page {page} of {Math.ceil(total / 20)} ({total} total)
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="px-3 py-1 rounded border border-slate-300 disabled:opacity-40"
            >
              Prev
            </button>
            <button
              type="button"
              disabled={page * 20 >= total}
              onClick={() => setPage((p) => p + 1)}
              className="px-3 py-1 rounded border border-slate-300 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {/* Application Review Detail Modal */}
      {(selectedDetail || loadingDetail) && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Volunteer Application Review"
          className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4 overflow-y-auto"
        >
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-4xl w-full p-6 space-y-5 my-8 max-h-[92vh] overflow-y-auto">
            {loadingDetail || !selectedDetail ? (
              <p className="text-center py-10 text-sm text-slate-500">
                Loading full application dossier...
              </p>
            ) : (
              <>
                <div className="flex items-start justify-between border-b border-slate-200 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <p className="text-xs font-mono text-teal-700 font-bold">
                        {selectedDetail.application_code}
                      </p>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize ${
                          APP_STATUS_BADGE[selectedDetail.status] || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {selectedDetail.status.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <h3 className="text-lg font-bold text-slate-900 mt-0.5">
                      {selectedDetail.full_name} ({selectedDetail.calculated_age} yrs)
                    </h3>
                    <p className="text-xs text-slate-500">
                      {selectedDetail.primary_phone} • {selectedDetail.email}
                      {selectedDetail.branch_name ? ` • Branch: ${selectedDetail.branch_name}` : ''}
                    </p>
                  </div>
                  <button
                    type="button"
                    aria-label="Close application review"
                    onClick={() => {
                      clearPreviewState();
                      setSelectedDetail(null);
                    }}
                    className="text-slate-400 hover:text-slate-700 p-1"
                  >
                    ✕
                  </button>
                </div>

                {/* Entered Identity & Gov ID Comparison Summary */}
                <div className="p-4 rounded-xl bg-teal-50/60 border border-teal-200 space-y-3">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-teal-900 flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4 text-teal-700" />
                      <span>Applicant Identity &amp; Entered Details (For Human Comparison)</span>
                    </h4>
                    <span className="text-[11px] text-teal-800 bg-white/80 border border-teal-200 px-2 py-0.5 rounded">
                      Human reviewer confirmation required
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                    <div className="bg-white rounded-lg border border-teal-100 p-2.5">
                      <span className="text-[11px] text-slate-500 block">Entered Full Name</span>
                      <strong className="text-slate-900 text-sm">{selectedDetail.full_name}</strong>
                    </div>
                    <div className="bg-white rounded-lg border border-teal-100 p-2.5">
                      <span className="text-[11px] text-slate-500 block">Date of Birth &amp; Age</span>
                      <strong className="text-slate-900 text-sm">
                        {formatDateDisplay(selectedDetail.date_of_birth)} ({selectedDetail.calculated_age} yrs)
                      </strong>
                      {selectedDetail.is_minor && (
                        <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-bold">
                          MINOR
                        </span>
                      )}
                    </div>
                    <div className="bg-white rounded-lg border border-teal-100 p-2.5">
                      <span className="text-[11px] text-slate-500 block">Government ID Details</span>
                      {govMeta ? (
                        <div>
                          <strong className="text-slate-900">
                            {GOV_ID_TYPE_LABELS[govMeta.document_type] || govMeta.document_type}
                          </strong>
                          <span className="block font-mono text-[11px] text-slate-600 mt-0.5">
                            Ref: {govMeta.document_number_masked || 'Not entered'}
                          </span>
                        </div>
                      ) : (
                        <span className="text-slate-400">No Government ID submitted</span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Structured Profile Overview */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Personal, Address &amp; Occupation</p>
                    <p>
                      Gender: <strong>{selectedDetail.gender || 'Not specified'}</strong> •
                      WhatsApp: <strong>{selectedDetail.whatsapp_phone}</strong>
                    </p>
                    <p>
                      {selectedDetail.address_line}, {selectedDetail.city_locality},{' '}
                      {selectedDetail.district}, {selectedDetail.state} - {selectedDetail.pin_code} ({selectedDetail.country})
                    </p>
                    <p className="capitalize">
                      Occupation: <strong>{selectedDetail.occupation.replace(/_/g, ' ')}</strong>
                      {selectedDetail.occupation_details ? ` (${selectedDetail.occupation_details})` : ''}
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Emergency Contact</p>
                    <p>
                      {selectedDetail.emergency_contact_name} (
                      {selectedDetail.emergency_contact_relationship})
                    </p>
                    <p>{selectedDetail.emergency_contact_phone}</p>
                    {selectedDetail.emergency_contact_alternate && (
                      <p className="text-slate-500">Alt: {selectedDetail.emergency_contact_alternate}</p>
                    )}
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Availability &amp; Interests</p>
                    <p>Days: {selectedDetail.availability_days.join(', ') || '—'}</p>
                    <p>Slots: {selectedDetail.availability_time_slots.join(', ') || '—'}</p>
                    {selectedDetail.preferred_hours_per_week !== null &&
                      selectedDetail.preferred_hours_per_week !== undefined && (
                        <p>Preferred Hours/Week: {selectedDetail.preferred_hours_per_week}</p>
                      )}
                    <p>Interests: {selectedDetail.areas_of_interest.join(', ') || '—'}</p>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Skills, Experience &amp; Consents</p>
                    <p>Skills: {selectedDetail.skills.join(', ') || '—'}</p>
                    <p>Prior Experience: {selectedDetail.has_prior_experience ? 'Yes' : 'No'}</p>
                    <p>Consents accepted: {selectedDetail.consents.length} versioned records</p>
                    {selectedDetail.is_minor && (
                      <p className="text-amber-800 font-semibold">
                        Minor Guardian: {selectedDetail.guardian_name} (
                        {selectedDetail.guardian_relationship}, {selectedDetail.guardian_phone})
                      </p>
                    )}
                  </div>
                </div>

                {/* Encrypted Documents List & Controls */}
                <div className="space-y-3">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Submitted Encrypted Documents (Private Storage)
                  </h4>

                  {/* Government ID Card */}
                  {govMeta ? (
                    <div className="p-4 rounded-xl border border-sky-200 bg-sky-50/40 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="text-xs font-bold text-slate-900">
                              Government ID — {GOV_ID_TYPE_LABELS[govMeta.document_type] || govMeta.document_type}
                            </span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize ${
                                GOV_ID_STATUS_BADGE[govMeta.verification_status] ||
                                'bg-slate-100 text-slate-700'
                              }`}
                            >
                              {govMeta.verification_status.replace(/_/g, ' ')}
                            </span>
                            {govMeta.is_encrypted && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-semibold">
                                AES-256-GCM Encrypted
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-600 mt-0.5">
                            Masked Number:{' '}
                            <span className="font-mono font-semibold">
                              {govMeta.document_number_masked || 'Not provided'}
                            </span>
                          </p>
                        </div>
                      </div>

                      {/* Front and Back Document Rows */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        {govFrontTarget && (
                          <div className="p-3 rounded-lg bg-white border border-sky-200 flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <p className="text-xs font-semibold text-slate-900 truncate">
                                {govFrontTarget.fileName}
                              </p>
                              <p className="text-[11px] text-slate-500">
                                Front Side • {govMeta.front_mime_type} •{' '}
                                {formatFileSize(govMeta.front_file_size)}
                              </p>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <button
                                type="button"
                                onClick={() => void openAuthorizedPreview(govFrontTarget, false)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold"
                              >
                                <Eye className="w-3.5 h-3.5" />
                                <span>Preview Front</span>
                              </button>
                              <button
                                type="button"
                                aria-label="Download Government ID Front"
                                disabled={downloadingKey === 'gov-front'}
                                onClick={() => void handleSecureDownload(govFrontTarget)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold disabled:opacity-50"
                              >
                                <Download className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </div>
                        )}

                        {govBackTarget ? (
                          <div className="p-3 rounded-lg bg-white border border-sky-200 flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <p className="text-xs font-semibold text-slate-900 truncate">
                                {govBackTarget.fileName}
                              </p>
                              <p className="text-[11px] text-slate-500">
                                Back Side • {govMeta.back_mime_type || 'image/jpeg'}
                                {govMeta.back_file_size
                                  ? ` • ${formatFileSize(govMeta.back_file_size)}`
                                  : ''}
                              </p>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <button
                                type="button"
                                onClick={() => void openAuthorizedPreview(govBackTarget, false)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold"
                              >
                                <Eye className="w-3.5 h-3.5" />
                                <span>Preview Back</span>
                              </button>
                              <button
                                type="button"
                                aria-label="Download Government ID Back"
                                disabled={downloadingKey === 'gov-back'}
                                onClick={() => void handleSecureDownload(govBackTarget)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold disabled:opacity-50"
                              >
                                <Download className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </div>
                        ) : (
                          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 flex items-center text-[11px] text-slate-500">
                            No back-side Government ID image uploaded.
                          </div>
                        )}
                      </div>

                      {/* Human Reviewer Gov ID Verification Decision */}
                      <div className="pt-2 border-t border-sky-200/70 flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          value={govIdNotes}
                          onChange={(e) => setGovIdNotes(e.target.value)}
                          placeholder="Gov ID human verification note (required for re-upload/reject)"
                          className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
                        />
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => void handleGovIdVerification('approved')}
                          className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50"
                        >
                          Verify ID Match
                        </button>
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => void handleGovIdVerification('correction_requested')}
                          className="px-2.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold disabled:opacity-50"
                        >
                          Request ID Re-upload
                        </button>
                        <button
                          type="button"
                          disabled={actionBusy}
                          onClick={() => void handleGovIdVerification('rejected')}
                          className="px-2.5 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold disabled:opacity-50"
                        >
                          Reject ID
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-500">
                      No Government ID document was attached to this application.
                    </div>
                  )}

                  {/* Supporting Documents */}
                  {selectedDetail.documents.length > 0 ? (
                    <div className="space-y-2">
                      <p className="text-xs font-semibold text-slate-700">
                        Supporting Documents ({selectedDetail.documents.length})
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        {selectedDetail.documents.map((doc) => {
                          const target: PreviewTarget = {
                            kind: 'supporting',
                            applicationId: selectedDetail.id,
                            documentId: doc.id,
                            fileName: doc.file_name,
                            mimeType: doc.mime_type,
                            label: doc.title || doc.file_name,
                          };
                          return (
                            <div
                              key={doc.id}
                              className="p-3 rounded-lg bg-white border border-teal-200 flex items-center justify-between gap-2"
                            >
                              <div className="min-w-0">
                                <div className="flex items-center gap-1.5">
                                  <FileText className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                                  <p className="text-xs font-semibold text-slate-900 truncate">
                                    {doc.file_name}
                                  </p>
                                </div>
                                <p className="text-[11px] text-slate-500 mt-0.5 capitalize">
                                  {doc.category.replace(/_/g, ' ')} • {doc.mime_type} •{' '}
                                  {formatFileSize(doc.file_size_bytes)}
                                </p>
                              </div>
                              <div className="flex items-center gap-1.5 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => void openAuthorizedPreview(target, false)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                                >
                                  <Eye className="w-3.5 h-3.5" />
                                  <span>Preview</span>
                                </button>
                                <button
                                  type="button"
                                  aria-label={`Download ${doc.file_name}`}
                                  disabled={downloadingKey === `doc-${doc.id}`}
                                  onClick={() => void handleSecureDownload(target)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold disabled:opacity-50"
                                >
                                  <Download className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-slate-400">No supporting documents attached.</p>
                  )}

                  {/* Inline Document Comparison Inspector */}
                  {previewState.target && (
                    <div
                      data-testid="inline-document-preview-panel"
                      className="rounded-xl border border-slate-300 bg-slate-50 overflow-hidden"
                    >
                      <div className="px-4 py-2.5 bg-slate-900 text-white flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-xs font-bold truncate">
                            {previewState.target.label} — {previewState.fileName}
                          </p>
                          <p className="text-[11px] text-slate-300">
                            Compare against: <strong>{selectedDetail.full_name}</strong> • DOB:{' '}
                            <strong>{formatDateDisplay(selectedDetail.date_of_birth)}</strong>
                            {govMeta?.document_number_masked
                              ? ` • ID Ref: ${govMeta.document_number_masked}`
                              : ''}
                          </p>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <button
                            type="button"
                            onClick={() =>
                              setPreviewState((s) => ({ ...s, modalOpen: true }))
                            }
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
                          >
                            <Maximize2 className="w-3.5 h-3.5" />
                            <span>Full Screen</span>
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              previewState.target &&
                              void handleSecureDownload(previewState.target)
                            }
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-700 hover:bg-teal-600 text-xs font-semibold text-white"
                          >
                            <Download className="w-3.5 h-3.5" />
                            <span>Download</span>
                          </button>
                          <button
                            type="button"
                            aria-label="Close inline document preview"
                            onClick={clearPreviewState}
                            className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-300"
                          >
                            ✕
                          </button>
                        </div>
                      </div>

                      <div className="p-4 flex items-center justify-center min-h-[260px] max-h-[55vh] overflow-auto">
                        {previewState.loading ? (
                          <div className="text-center text-slate-600 space-y-2 py-8">
                            <Loader2 className="w-7 h-7 animate-spin mx-auto text-teal-600" />
                            <p className="text-xs font-semibold">
                              Decrypting private document securely...
                            </p>
                          </div>
                        ) : previewState.error || inlineImgFailed ? (
                          <div
                            role="alert"
                            className="bg-rose-50 border border-rose-200 text-rose-900 rounded-xl p-5 max-w-md text-center space-y-3"
                          >
                            <AlertCircle className="w-7 h-7 text-rose-600 mx-auto" />
                            <p className="text-xs font-bold">Unable to preview document</p>
                            <p className="text-xs text-rose-800">
                              {previewState.error ||
                                'Inline image rendering failed. You can retry or use secure download.'}
                            </p>
                            <div className="flex items-center justify-center gap-2">
                              <button
                                type="button"
                                onClick={() =>
                                  previewState.target &&
                                  void openAuthorizedPreview(previewState.target, false)
                                }
                                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold"
                              >
                                <RefreshCw className="w-3.5 h-3.5" />
                                <span>Retry</span>
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  previewState.target &&
                                  void handleSecureDownload(previewState.target)
                                }
                                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                              >
                                <Download className="w-3.5 h-3.5" />
                                <span>Download Safely</span>
                              </button>
                            </div>
                          </div>
                        ) : previewState.url && inlineFormat.kind === 'image' ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={previewState.url}
                            alt={previewState.fileName}
                            onError={() => setInlineImgFailed(true)}
                            className="max-w-full max-h-[48vh] object-contain rounded-lg shadow border border-slate-200 bg-white"
                          />
                        ) : previewState.url && inlineFormat.kind === 'pdf' ? (
                          <iframe
                            src={previewState.url}
                            title={`Preview: ${previewState.fileName}`}
                            className="w-full h-[48vh] rounded-lg border border-slate-200 bg-white"
                          />
                        ) : (
                          <div className="text-center space-y-2.5 p-6 bg-white rounded-lg border border-slate-200">
                            <CheckCircle2 className="w-6 h-6 text-slate-400 mx-auto hidden" />
                            <FileText className="w-8 h-8 text-slate-400 mx-auto" />
                            <p className="text-xs font-semibold text-slate-800">
                              Inline preview is unavailable for this format ({inlineFormat.resolvedMime}).
                            </p>
                            <button
                              type="button"
                              onClick={() =>
                                previewState.target &&
                                void handleSecureDownload(previewState.target)
                              }
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                            >
                              <Download className="w-3.5 h-3.5" />
                              <span>Download Securely</span>
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>

                {/* Background Check Control */}
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                    Background &amp; Safeguarding Verification
                  </h4>
                  <div className="flex flex-wrap gap-2 items-center">
                    <select
                      value={bgStatus}
                      onChange={(e) => setBgStatus(e.target.value as BackgroundCheckStatus)}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
                    >
                      <option value="not_required">Not Required</option>
                      <option value="not_started">Not Started</option>
                      <option value="pending">Pending</option>
                      <option value="submitted">Submitted</option>
                      <option value="under_review">Under Review</option>
                      <option value="verified">Verified</option>
                      <option value="rejected">Rejected</option>
                      <option value="expired">Expired</option>
                    </select>
                    <input
                      type="text"
                      value={bgNotes}
                      onChange={(e) => setBgNotes(e.target.value)}
                      placeholder="Verification notes (internal)"
                      className="flex-1 min-w-[200px] px-3 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
                    />
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() => void handleUpdateBgCheck()}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold"
                    >
                      Save Check
                    </button>
                  </div>
                </div>

                {/* Review Actions */}
                {!['approved', 'rejected', 'withdrawn'].includes(selectedDetail.status) && (
                  <div className="p-4 rounded-xl border border-teal-200 bg-teal-50/40 space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">
                          Assign Branch (Optional)
                        </label>
                        <select
                          value={reviewBranchId}
                          onChange={(e) => setReviewBranchId(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                        >
                          <option value="">Organization HQ / General</option>
                          {branches.map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">
                          Reason (Required for Info Request / Rejection)
                        </label>
                        <input
                          type="text"
                          value={reviewReason}
                          onChange={(e) => setReviewReason(e.target.value)}
                          placeholder="Enter clear reviewer feedback..."
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => void handleReviewDecision('under_review')}
                        className="px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
                      >
                        Mark Under Review
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => void handleReviewDecision('additional_info_requested')}
                        className="px-3.5 py-2 rounded-lg bg-purple-600 hover:bg-purple-700 text-white text-xs font-semibold"
                      >
                        Request Additional Info
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => void handleReviewDecision('approved')}
                        className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold"
                      >
                        Approve &amp; Create Membership
                      </button>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => void handleReviewDecision('rejected')}
                        className="px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      <DocumentPreviewModal
        isOpen={previewState.modalOpen}
        onClose={() => setPreviewState((s) => ({ ...s, modalOpen: false }))}
        fileName={previewState.fileName}
        mimeType={previewState.mimeType}
        previewUrl={previewState.url}
        isLoading={previewState.loading}
        error={previewState.error}
        comparisonHeader={comparisonHeaderNode}
        onRetry={
          previewState.target
            ? () => {
                if (previewState.target) {
                  void openAuthorizedPreview(previewState.target, true);
                }
              }
            : undefined
        }
        onDownload={
          previewState.target
            ? () => {
                if (previewState.target) {
                  void handleSecureDownload(previewState.target);
                }
              }
            : undefined
        }
        downloading={Boolean(downloadingKey)}
      />
    </div>
  );
}
