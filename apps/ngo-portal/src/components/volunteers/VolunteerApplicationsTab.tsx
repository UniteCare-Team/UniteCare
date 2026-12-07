'use client';

import React, { useCallback, useEffect, useState } from 'react';
import type {
  BackgroundCheckStatus,
  Branch,
  VolunteerApplicationDetailDTO,
  VolunteerApplicationSummaryDTO,
} from '@unitecare/api-client';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { DocumentPreviewModal } from '@/components/volunteers/DocumentUploadPreview';

interface VolunteerApplicationsTabProps {
  organizationId: string;
  branches: Branch[];
  onChanged: () => void;
}

const APP_STATUS_BADGE: Record<string, string> = {
  submitted: 'bg-sky-100 text-sky-800',
  under_review: 'bg-amber-100 text-amber-800',
  additional_info_requested: 'bg-purple-100 text-purple-800',
  resubmitted: 'bg-indigo-100 text-indigo-800',
  approved: 'bg-emerald-100 text-emerald-800',
  rejected: 'bg-rose-100 text-rose-800',
  withdrawn: 'bg-slate-200 text-slate-700',
};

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
  const [actionBusy, setActionBusy] = useState(false);

  // Authorized document preview modal state
  const [previewState, setPreviewState] = useState<{
    open: boolean;
    fileName: string;
    mimeType: string;
    url: string | null;
    loading: boolean;
    error: string | null;
  }>({ open: false, fileName: '', mimeType: '', url: null, loading: false, error: null });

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
    setLoadingDetail(true);
    setError(null);
    setReviewReason('');
    try {
      const detail = await apiClient.volunteers.getOrgApplication(organizationId, appId);
      setSelectedDetail(detail);
      setReviewBranchId(detail.branch_id || '');
      setBgStatus(detail.background_check_status);
      setBgNotes(detail.background_check_notes || '');
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Failed to load application details.'));
    } finally {
      setLoadingDetail(false);
    }
  };

  const openAuthorizedPreview = async (fileUrl: string, fileName: string, mimeType: string) => {
    setPreviewState({
      open: true,
      fileName,
      mimeType,
      url: null,
      loading: true,
      error: null,
    });
    try {
      const resp = await fetch(fileUrl, { credentials: 'include' });
      if (!resp.ok) throw new Error(`Access denied or document unavailable (${resp.status}).`);
      const blob = await resp.blob();
      const objUrl = URL.createObjectURL(blob);
      setPreviewState({
        open: true,
        fileName,
        mimeType: blob.type || mimeType,
        url: objUrl,
        loading: false,
        error: null,
      });
    } catch (err: unknown) {
      setPreviewState({
        open: true,
        fileName,
        mimeType,
        url: null,
        loading: false,
        error: err instanceof Error ? err.message : 'Unable to load encrypted document.',
      });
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
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-3xl w-full p-6 space-y-5 my-8 max-h-[90vh] overflow-y-auto">
            {loadingDetail || !selectedDetail ? (
              <p className="text-center py-10 text-sm text-slate-500">
                Loading full application dossier...
              </p>
            ) : (
              <>
                <div className="flex items-start justify-between border-b border-slate-200 pb-3">
                  <div>
                    <p className="text-xs font-mono text-teal-700 font-bold">
                      {selectedDetail.application_code}
                    </p>
                    <h3 className="text-lg font-bold text-slate-900">
                      {selectedDetail.full_name} ({selectedDetail.calculated_age} yrs)
                    </h3>
                    <p className="text-xs text-slate-500">
                      {selectedDetail.primary_phone} • {selectedDetail.email}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedDetail(null)}
                    className="text-slate-400 hover:text-slate-700 p-1"
                  >
                    ✕
                  </button>
                </div>

                {/* Structured Profile Overview */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Address &amp; Occupation</p>
                    <p>
                      {selectedDetail.address_line}, {selectedDetail.city_locality},{' '}
                      {selectedDetail.district}, {selectedDetail.state} - {selectedDetail.pin_code}
                    </p>
                    <p className="capitalize">
                      Occupation: <strong>{selectedDetail.occupation.replace(/_/g, ' ')}</strong>
                    </p>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Emergency Contact</p>
                    <p>
                      {selectedDetail.emergency_contact_name} (
                      {selectedDetail.emergency_contact_relationship})
                    </p>
                    <p>{selectedDetail.emergency_contact_phone}</p>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Availability &amp; Interests</p>
                    <p>Days: {selectedDetail.availability_days.join(', ') || '—'}</p>
                    <p>Slots: {selectedDetail.availability_time_slots.join(', ') || '—'}</p>
                    <p>Interests: {selectedDetail.areas_of_interest.join(', ') || '—'}</p>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
                    <p className="font-bold text-slate-700">Skills &amp; Consents</p>
                    <p>Skills: {selectedDetail.skills.join(', ') || '—'}</p>
                    <p>Consents accepted: {selectedDetail.consents.length} versioned records</p>
                    {selectedDetail.is_minor && (
                      <p className="text-amber-800 font-semibold">
                        Minor Guardian: {selectedDetail.guardian_name} (
                        {selectedDetail.guardian_phone})
                      </p>
                    )}
                  </div>
                </div>

                {/* Encrypted Documents with Tap-to-Preview */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Uploaded Private Documents
                  </h4>
                  <div className="flex flex-wrap gap-2">
                    {selectedDetail.government_id_metadata && (
                      <button
                        type="button"
                        onClick={() =>
                          void openAuthorizedPreview(
                            apiClient.members.getMemberGovIdFileUrl(
                              organizationId,
                              selectedDetail.user_id,
                              selectedDetail.government_id_metadata!.id,
                              'front'
                            ),
                            `GovID-${selectedDetail.government_id_metadata!.document_type}-front`,
                            selectedDetail.government_id_metadata!.front_mime_type
                          )
                        }
                        className="px-3 py-1.5 rounded-lg bg-sky-50 border border-sky-200 text-sky-900 text-xs font-semibold hover:bg-sky-100"
                      >
                        Preview Gov ID ({selectedDetail.government_id_metadata.document_type})
                      </button>
                    )}
                    {selectedDetail.documents.map((doc) => (
                      <button
                        key={doc.id}
                        type="button"
                        onClick={() =>
                          void openAuthorizedPreview(
                            apiClient.volunteers.getDocumentFileUrl(selectedDetail.id, doc.id),
                            doc.file_name,
                            doc.mime_type
                          )
                        }
                        className="px-3 py-1.5 rounded-lg bg-teal-50 border border-teal-200 text-teal-900 text-xs font-semibold hover:bg-teal-100"
                      >
                        Preview {doc.file_name}
                      </button>
                    ))}
                    {!selectedDetail.government_id_metadata &&
                      selectedDetail.documents.length === 0 && (
                        <p className="text-xs text-slate-400">No documents attached.</p>
                      )}
                  </div>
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
        isOpen={previewState.open}
        onClose={() => {
          if (previewState.url) URL.revokeObjectURL(previewState.url);
          setPreviewState((s) => ({ ...s, open: false, url: null }));
        }}
        fileName={previewState.fileName}
        mimeType={previewState.mimeType}
        previewUrl={previewState.url}
        isLoading={previewState.loading}
        error={previewState.error}
      />
    </div>
  );
}
