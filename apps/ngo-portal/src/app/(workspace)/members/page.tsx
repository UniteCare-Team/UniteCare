'use client';

import React, { useCallback, useEffect, useRef, useState } from 'react';
import type {
  Branch,
  FieldSubmissionDTO,
  GovernmentIDMetadataDTO,
  MemberAuditLogDTO,
  MembershipRequestDTO,
  MembershipStatus,
  MemberSummaryDTO,
  VolunteerDashboardSummaryDTO,
  VolunteerInvitationDTO,
} from '@unitecare/api-client';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { InviteVolunteerDialog } from '@/components/InviteVolunteerDialog';
import { AddVolunteerDialog } from '@/components/volunteers/AddVolunteerDialog';
import {
  DocumentPreviewModal,
  resolveSafePreviewFormat,
} from '@/components/volunteers/DocumentUploadPreview';
import { VolunteerApplicationsTab } from '@/components/volunteers/VolunteerApplicationsTab';

type ActiveTab = 'directory' | 'applications' | 'requests' | 'invitations' | 'submissions';

const STATUS_BADGE_MAP: Record<string, string> = {
  active: 'bg-emerald-100 text-emerald-800',
  pending_approval: 'bg-amber-100 text-amber-800',
  membership_requested: 'bg-amber-100 text-amber-800',
  invited: 'bg-blue-100 text-blue-800',
  registration_pending: 'bg-sky-100 text-sky-800',
  restricted: 'bg-orange-100 text-orange-800',
  suspended: 'bg-rose-100 text-rose-800',
  deactivated: 'bg-slate-200 text-slate-700',
  removed: 'bg-slate-200 text-slate-600',
  pending: 'bg-amber-100 text-amber-800',
  approved: 'bg-emerald-100 text-emerald-800',
  rejected: 'bg-rose-100 text-rose-800',
  correction_requested: 'bg-purple-100 text-purple-800',
};

export default function MembersManagementPage() {
  const { organization } = useAuth();
  const orgId = organization?.id;

  const [activeTab, setActiveTab] = useState<ActiveTab>('directory');
  const [branches, setBranches] = useState<Branch[]>([]);
  const [members, setMembers] = useState<MemberSummaryDTO[]>([]);
  const [membersTotal, setMembersTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [branchFilter, setBranchFilter] = useState('all');

  const [requests, setRequests] = useState<MembershipRequestDTO[]>([]);
  const [invitations, setInvitations] = useState<VolunteerInvitationDTO[]>([]);
  const [submissions, setSubmissions] = useState<FieldSubmissionDTO[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [addVolunteerOpen, setAddVolunteerOpen] = useState(false);
  const [volunteerSummary, setVolunteerSummary] =
    useState<VolunteerDashboardSummaryDTO | null>(null);
  const [selectedMember, setSelectedMember] = useState<MemberSummaryDTO | null>(null);
  const [memberAudit, setMemberAudit] = useState<MemberAuditLogDTO[]>([]);
  const [memberGovId, setMemberGovId] = useState<GovernmentIDMetadataDTO | null>(null);
  const [recoveryTokenOutput, setRecoveryTokenOutput] = useState<string | null>(null);
  const [memberGovPreview, setMemberGovPreview] = useState<{
    open: boolean;
    side: 'front' | 'back';
    fileName: string;
    mimeType: string;
    url: string | null;
    loading: boolean;
    error: string | null;
  }>({
    open: false,
    side: 'front',
    fileName: '',
    mimeType: '',
    url: null,
    loading: false,
    error: null,
  });
  const memberPreviewUrlRef = useRef<string | null>(null);

  const closeMemberGovPreview = useCallback(() => {
    if (memberPreviewUrlRef.current) {
      URL.revokeObjectURL(memberPreviewUrlRef.current);
      memberPreviewUrlRef.current = null;
    }
    setMemberGovPreview((s) => ({ ...s, open: false, url: null, error: null }));
  }, []);

  useEffect(() => {
    return () => {
      if (memberPreviewUrlRef.current) {
        URL.revokeObjectURL(memberPreviewUrlRef.current);
      }
    };
  }, []);

  // Request approval inline selections
  const [reqBranchMap, setReqBranchMap] = useState<Record<string, string>>({});
  const [reqRoleMap, setReqRoleMap] = useState<Record<string, string>>({});
  const [rejectModalReq, setRejectModalReq] = useState<MembershipRequestDTO | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [correctionModalReq, setCorrectionModalReq] =
    useState<MembershipRequestDTO | null>(null);
  const [correctionNotes, setCorrectionNotes] = useState('');

  const loadAll = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    setError(null);
    try {
      const [branchRes, memRes, reqRes, invRes, subRes, volSummaryRes] = await Promise.all([
        apiClient.branches.list({ organization_id: orgId }).catch(() => ({ items: [] })),
        apiClient.members
          .list(orgId, {
            search: search || undefined,
            status: statusFilter !== 'all' ? statusFilter : undefined,
            branch_id: branchFilter !== 'all' ? branchFilter : undefined,
            page,
            page_size: 20,
          })
          .catch(() => ({ items: [], total: 0, page: 1, page_size: 20 })),
        apiClient.governance.listMembershipRequests(orgId).catch(() => []),
        apiClient.members.listVolunteerInvitations(orgId).catch(() => []),
        apiClient.members.listOrganizationSubmissions(orgId).catch(() => []),
        apiClient.volunteers.getDashboardSummary(orgId).catch(() => null),
      ]);
      setBranches(
        Array.isArray(branchRes)
          ? branchRes
          : Array.isArray((branchRes as { items?: Branch[] })?.items)
            ? (branchRes as { items: Branch[] }).items
            : []
      );
      setMembers(memRes.items || []);
      setMembersTotal(memRes.total || 0);
      setRequests(Array.isArray(reqRes) ? reqRes : []);
      setInvitations(Array.isArray(invRes) ? invRes : []);
      setSubmissions(Array.isArray(subRes) ? subRes : []);
      setVolunteerSummary(volSummaryRes);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load member data.');
    } finally {
      setLoading(false);
    }
  }, [orgId, search, statusFilter, branchFilter, page]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const openMemberDetails = async (mem: MemberSummaryDTO) => {
    if (!orgId) return;
    setSelectedMember(mem);
    setRecoveryTokenOutput(null);
    setMemberGovId(null);
    setMemberAudit([]);
    try {
      const [logs, gov] = await Promise.all([
        apiClient.members.listAuditLogs(orgId, mem.id).catch(() => []),
        apiClient.members.getMemberGovernmentId(orgId, mem.user_id).catch(() => null),
      ]);
      setMemberAudit(logs);
      setMemberGovId(gov);
    } catch {
      // Non-blocking
    }
  };

  const handleMemberStatusChange = async (
    mem: MemberSummaryDTO,
    newStatus: MembershipStatus,
    reason?: string
  ) => {
    if (!orgId) return;
    setBanner(null);
    try {
      const updated = await apiClient.members.update(orgId, mem.id, {
        status: newStatus,
        reason,
      });
      setSelectedMember(updated);
      setBanner(`Member ${updated.member_code} status updated to ${updated.status}.`);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update member status.');
    }
  };

  const handleMemberBranchChange = async (mem: MemberSummaryDTO, newBranchId: string) => {
    if (!orgId) return;
    try {
      const updated = await apiClient.members.update(orgId, mem.id, {
        branch_id: newBranchId || null,
        clear_branch: !newBranchId,
      });
      setSelectedMember(updated);
      setBanner(`Branch assignment updated for ${updated.member_code}.`);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update branch.');
    }
  };

  const openMemberGovIdPreview = async (side: 'front' | 'back') => {
    if (!orgId || !selectedMember || !memberGovId) return;
    if (memberPreviewUrlRef.current) {
      URL.revokeObjectURL(memberPreviewUrlRef.current);
      memberPreviewUrlRef.current = null;
    }
    const rawMime =
      side === 'front' ? memberGovId.front_mime_type : memberGovId.back_mime_type || 'image/jpeg';
    const fileName = `GovID-${memberGovId.document_type}-${side}`;
    setMemberGovPreview({
      open: true,
      side,
      fileName,
      mimeType: rawMime,
      url: null,
      loading: true,
      error: null,
    });
    try {
      const res = await apiClient.members.fetchMemberGovIdFile(
        orgId,
        selectedMember.user_id,
        memberGovId.id,
        side
      );
      const resolvedName = res.fileName || fileName;
      const { resolvedMime } = resolveSafePreviewFormat(
        res.contentType || res.blob.type || rawMime,
        resolvedName
      );
      const typedBlob =
        res.blob.type === resolvedMime
          ? res.blob
          : new Blob([res.blob], { type: resolvedMime });
      const objUrl = URL.createObjectURL(typedBlob);
      memberPreviewUrlRef.current = objUrl;
      setMemberGovPreview({
        open: true,
        side,
        fileName: resolvedName,
        mimeType: resolvedMime,
        url: objUrl,
        loading: false,
        error: null,
      });
    } catch (err: unknown) {
      setMemberGovPreview((s) => ({
        ...s,
        loading: false,
        error: getSafeUserErrorMessage(err, 'Unable to decrypt Government ID document.'),
      }));
    }
  };

  const handleGovIdDecision = async (
    decision: 'approved' | 'rejected' | 'correction_requested'
  ) => {
    if (!orgId || !selectedMember || !memberGovId) return;
    try {
      const updated = await apiClient.members.reviewMemberGovernmentId(
        orgId,
        selectedMember.user_id,
        memberGovId.id,
        { decision }
      );
      setMemberGovId(updated);
      setBanner(`Government ID marked as ${decision}.`);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to review Government ID.');
    }
  };

  const handleIssueRecoveryToken = async (mem: MemberSummaryDTO) => {
    if (!orgId) return;
    try {
      const res = await apiClient.members.authorizeRecovery({
        user_id: mem.user_id,
        organization_id: orgId,
        reason: 'NGO-assisted lost-phone recovery verification',
      });
      setRecoveryTokenOutput(res.recovery_token);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to authorize recovery.');
    }
  };

  const handleApproveRequest = async (req: MembershipRequestDTO) => {
    if (!orgId) return;
    try {
      const branchId = reqBranchMap[req.id] ?? req.branch_id ?? undefined;
      const assignedRole = reqRoleMap[req.id] ?? req.requested_role;
      await apiClient.governance.approveMembershipRequest(orgId, req.id, {
        assigned_role: assignedRole,
        branch_id: branchId || null,
        scope_type: branchId ? 'branch' : 'organization',
      });
      setBanner(`Approved membership request for ${req.applicant_full_name}.`);
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to approve request.');
    }
  };

  const handleRejectRequest = async () => {
    if (!orgId || !rejectModalReq || rejectReason.trim().length < 3) return;
    try {
      await apiClient.governance.rejectMembershipRequest(orgId, rejectModalReq.id, {
        decision_reason: rejectReason.trim(),
      });
      setRejectModalReq(null);
      setRejectReason('');
      setBanner('Membership request rejected.');
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to reject request.');
    }
  };

  const handleRequestCorrection = async () => {
    if (!orgId || !correctionModalReq || correctionNotes.trim().length < 3) return;
    try {
      await apiClient.members.requestMembershipCorrection(
        orgId,
        correctionModalReq.id,
        correctionNotes.trim()
      );
      setCorrectionModalReq(null);
      setCorrectionNotes('');
      setBanner('Correction requested from applicant.');
      await loadAll();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to request correction.');
    }
  };

  const pendingReqCount = requests.filter((r) => r.status === 'pending').length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Members & Volunteers</h1>
          <p className="text-sm text-slate-500">
            Manage NGO and branch members, invite volunteers by mobile number, review membership
            requests, and verify field submissions.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => setAddVolunteerOpen(true)}
            className="px-4 py-2.5 rounded-lg bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 shadow-sm"
          >
            + Add Volunteer
          </button>
          <button
            type="button"
            onClick={() => setInviteOpen(true)}
            className="px-4 py-2.5 rounded-lg bg-teal-600 text-white text-sm font-semibold hover:bg-teal-700 shadow-sm"
          >
            + Invite Volunteer
          </button>
        </div>
      </div>

      {/* Real Backend Volunteer Dashboard Summary Metrics */}
      {volunteerSummary && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Active Volunteers
            </p>
            <p className="text-2xl font-extrabold text-emerald-700 mt-1">
              {volunteerSummary.active_volunteers}
            </p>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Pending Applications
            </p>
            <p className="text-2xl font-extrabold text-sky-700 mt-1">
              {volunteerSummary.pending_applications}
            </p>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Under Review
            </p>
            <p className="text-2xl font-extrabold text-amber-700 mt-1">
              {volunteerSummary.under_review_applications}
            </p>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Pending Invitations
            </p>
            <p className="text-2xl font-extrabold text-teal-700 mt-1">
              {volunteerSummary.pending_invitations}
            </p>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Needs Verification
            </p>
            <p className="text-2xl font-extrabold text-purple-700 mt-1">
              {volunteerSummary.volunteers_requiring_verification}
            </p>
          </div>
        </div>
      )}

      {banner && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800">
          {banner}
        </div>
      )}
      {error && (
        <div role="alert" className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* Tabs */}
      <div className="border-b border-slate-200 flex gap-6 text-sm font-medium">
        {(
          [
            ['directory', `Member Directory (${membersTotal})`],
            [
              'applications',
              `Volunteer Applications (${
                volunteerSummary
                  ? volunteerSummary.pending_applications +
                    volunteerSummary.under_review_applications
                  : 0
              })`,
            ],
            ['requests', `Membership Requests (${pendingReqCount})`],
            ['invitations', `Volunteer Invitations (${invitations.length})`],
            ['submissions', `Field Submissions (${submissions.length})`],
          ] as Array<[ActiveTab, string]>
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setActiveTab(key)}
            className={`pb-3 border-b-2 transition-colors ${
              activeTab === key
                ? 'border-teal-600 text-teal-700'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Tab 1b: Volunteer Applications Review */}
      {activeTab === 'applications' && orgId && (
        <VolunteerApplicationsTab
          organizationId={orgId}
          branches={branches}
          onChanged={() => {
            void loadAll();
          }}
        />
      )}

      {/* Tab 1: Member Directory */}
      {activeTab === 'directory' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <input
              type="search"
              placeholder="Search name, phone, or member ID..."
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
              <option value="active">Active</option>
              <option value="pending_approval">Pending Approval</option>
              <option value="membership_requested">Membership Requested</option>
              <option value="invited">Invited</option>
              <option value="restricted">Restricted</option>
              <option value="suspended">Suspended</option>
              <option value="deactivated">Deactivated</option>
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

          <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Member ID</th>
                  <th className="px-4 py-3">Name & Mobile</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Branch</th>
                  <th className="px-4 py-3">Gov ID</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                      Loading members...
                    </td>
                  </tr>
                ) : members.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                      No members found matching the current filters.
                    </td>
                  </tr>
                ) : (
                  members.map((m) => (
                    <tr key={m.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-700">
                        {m.member_code}
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">
                          {m.full_name || 'Unnamed Member'}
                        </div>
                        <div className="text-xs text-slate-500">{m.phone || '—'}</div>
                      </td>
                      <td className="px-4 py-3 capitalize text-xs">
                        {m.role_code.replace(/_/g, ' ')}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {m.branch_name || 'Organization HQ'}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                            STATUS_BADGE_MAP[m.gov_id_status || ''] ||
                            'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {m.gov_id_status || 'not uploaded'}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                            STATUS_BADGE_MAP[m.status] || 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {m.status.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => openMemberDetails(m)}
                          className="text-xs font-semibold text-teal-700 hover:underline"
                        >
                          Manage
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab 2: Membership Requests Queue */}
      {activeTab === 'requests' && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Applicant</th>
                <th className="px-4 py-3">Requested Role</th>
                <th className="px-4 py-3">Assign Branch</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Review Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {requests.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                    No incoming membership requests.
                  </td>
                </tr>
              ) : (
                requests.map((req) => (
                  <tr key={req.id}>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">
                        {req.applicant_full_name}
                      </div>
                      <div className="text-xs text-slate-500">
                        {req.applicant_phone || req.applicant_email || '—'}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={reqRoleMap[req.id] ?? req.requested_role}
                        disabled={req.status !== 'pending'}
                        onChange={(e) =>
                          setReqRoleMap((prev) => ({ ...prev, [req.id]: e.target.value }))
                        }
                        className="px-2 py-1 border border-slate-300 rounded text-xs bg-white"
                      >
                        <option value="volunteer">Volunteer</option>
                        <option value="branch_admin">Branch Admin</option>
                        <option value="department_operations_manager">Ops Manager</option>
                        <option value="finance_manager">Finance Manager</option>
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={reqBranchMap[req.id] ?? req.branch_id ?? ''}
                        disabled={req.status !== 'pending'}
                        onChange={(e) =>
                          setReqBranchMap((prev) => ({ ...prev, [req.id]: e.target.value }))
                        }
                        className="px-2 py-1 border border-slate-300 rounded text-xs bg-white"
                      >
                        <option value="">HQ / Organization-wide</option>
                        {branches.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                          STATUS_BADGE_MAP[req.status] || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {req.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right space-x-2">
                      {req.status === 'pending' && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleApproveRequest(req)}
                            className="px-2.5 py-1 rounded bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => setCorrectionModalReq(req)}
                            className="px-2.5 py-1 rounded bg-amber-500 text-white text-xs font-semibold hover:bg-amber-600"
                          >
                            Request Corrections
                          </button>
                          <button
                            type="button"
                            onClick={() => setRejectModalReq(req)}
                            className="px-2.5 py-1 rounded bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700"
                          >
                            Reject
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: Volunteer Phone Invitations */}
      {activeTab === 'invitations' && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Invite Code</th>
                <th className="px-4 py-3">Mobile Number</th>
                <th className="px-4 py-3">Branch</th>
                <th className="px-4 py-3">Account</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {invitations.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                    No volunteer invitations sent yet.
                  </td>
                </tr>
              ) : (
                invitations.map((inv) => (
                  <tr key={inv.id}>
                    <td className="px-4 py-3 font-mono text-xs font-semibold">
                      {inv.invite_code}
                    </td>
                    <td className="px-4 py-3 text-xs">{inv.invitee_phone}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {inv.branch_name || 'HQ'}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {inv.is_existing_user ? 'Existing User' : 'New Volunteer'}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                          STATUS_BADGE_MAP[inv.status] || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right space-x-2">
                      {inv.status === 'pending' && orgId && (
                        <>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.members.resendVolunteerInvitation(orgId, inv.id);
                              setBanner(`Resent invitation ${inv.invite_code}.`);
                              loadAll();
                            }}
                            className="text-xs text-teal-700 font-semibold hover:underline"
                          >
                            Resend
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.members.revokeVolunteerInvitation(orgId, inv.id);
                              setBanner(`Revoked invitation ${inv.invite_code}.`);
                              loadAll();
                            }}
                            className="text-xs text-rose-600 font-semibold hover:underline"
                          >
                            Revoke
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 4: Independent Field Submissions */}
      {activeTab === 'submissions' && (
        <div className="space-y-3">
          {submissions.length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-400">
              No field submissions have been directed to your organization yet.
            </div>
          ) : (
            submissions.map((sub) => (
              <div
                key={sub.id}
                className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap justify-between gap-4"
              >
                <div className="space-y-1 max-w-2xl">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-900">{sub.title}</span>
                    <span className="px-2 py-0.5 rounded-full text-xs bg-blue-100 text-blue-800 uppercase">
                      {sub.status}
                    </span>
                  </div>
                  <p className="text-sm text-slate-600">{sub.description}</p>
                  <p className="text-xs text-slate-400">
                    Reporter: {sub.reporter_display_name || 'Independent Worker'} · Category:{' '}
                    {sub.category}
                  </p>
                </div>
                {orgId && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        await apiClient.members.reviewSubmission(orgId, sub.id, {
                          status: 'verified',
                        });
                        setBanner(`Submission "${sub.title}" verified.`);
                        loadAll();
                      }}
                      className="px-3 py-1.5 rounded bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                    >
                      Verify
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await apiClient.members.reviewSubmission(orgId, sub.id, {
                          status: 'rejected',
                        });
                        setBanner(`Submission "${sub.title}" rejected.`);
                        loadAll();
                      }}
                      className="px-3 py-1.5 rounded bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      )}

      {/* Member Administration Modal */}
      {selectedMember && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Member Administration"
        >
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  {selectedMember.full_name || 'Member Details'}
                </h2>
                <p className="text-xs text-slate-500 font-mono">
                  {selectedMember.member_code} · {selectedMember.phone || '—'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedMember(null)}
                className="text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs bg-slate-50 p-3 rounded-lg">
              <div>
                <span className="text-slate-500">Status:</span>{' '}
                <strong className="uppercase">{selectedMember.status}</strong>
              </div>
              <div>
                <span className="text-slate-500">Role:</span>{' '}
                <strong>{selectedMember.role_code}</strong>
              </div>
              <div className="col-span-2">
                <label className="block text-slate-500 mb-1">Assign Branch:</label>
                <select
                  value={selectedMember.branch_id || ''}
                  onChange={(e) => handleMemberBranchChange(selectedMember, e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded bg-white text-xs"
                >
                  <option value="">Organization HQ</option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Government ID Review */}
            <div className="border rounded-lg p-3 space-y-2">
              <div className="text-xs font-semibold text-slate-700">
                Government ID Verification (Restricted Access)
              </div>
              {memberGovId ? (
                <div className="text-xs space-y-2">
                  <div>
                    Type: <strong>{memberGovId.document_type}</strong> · Masked Ref:{' '}
                    <span className="font-mono">{memberGovId.document_number_masked || '—'}</span> ·
                    Status: <strong className="uppercase">{memberGovId.verification_status}</strong>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => void openMemberGovIdPreview('front')}
                      className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white font-semibold"
                    >
                      Preview Front
                    </button>
                    {memberGovId.has_back_side && (
                      <button
                        type="button"
                        onClick={() => void openMemberGovIdPreview('back')}
                        className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white font-semibold"
                      >
                        Preview Back
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => handleGovIdDecision('approved')}
                      className="px-2.5 py-1 rounded bg-emerald-600 text-white font-semibold"
                    >
                      Approve ID
                    </button>
                    <button
                      type="button"
                      onClick={() => handleGovIdDecision('correction_requested')}
                      className="px-2.5 py-1 rounded bg-amber-500 text-white font-semibold"
                    >
                      Request Re-upload
                    </button>
                    <button
                      type="button"
                      onClick={() => handleGovIdDecision('rejected')}
                      className="px-2.5 py-1 rounded bg-rose-600 text-white font-semibold"
                    >
                      Reject ID
                    </button>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-slate-400">No government ID uploaded yet.</div>
              )}
            </div>

            {/* Lifecycle Controls */}
            <div className="space-y-2">
              <div className="text-xs font-semibold text-slate-700">Membership Controls</div>
              <div className="flex flex-wrap gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => handleMemberStatusChange(selectedMember, 'active')}
                  className="px-3 py-1.5 rounded bg-emerald-600 text-white font-semibold"
                >
                  Activate / Reactivate
                </button>
                <button
                  type="button"
                  onClick={() => handleMemberStatusChange(selectedMember, 'restricted')}
                  className="px-3 py-1.5 rounded bg-orange-500 text-white font-semibold"
                >
                  Restrict
                </button>
                <button
                  type="button"
                  onClick={() => handleMemberStatusChange(selectedMember, 'suspended')}
                  className="px-3 py-1.5 rounded bg-rose-600 text-white font-semibold"
                >
                  Suspend
                </button>
                <button
                  type="button"
                  onClick={() => handleMemberStatusChange(selectedMember, 'deactivated')}
                  className="px-3 py-1.5 rounded bg-slate-600 text-white font-semibold"
                >
                  Deactivate
                </button>
                <button
                  type="button"
                  onClick={() => handleMemberStatusChange(selectedMember, 'removed')}
                  className="px-3 py-1.5 rounded border border-rose-300 text-rose-700 font-semibold"
                >
                  Remove Membership
                </button>
              </div>
            </div>

            {/* NGO-Assisted Lost Phone Recovery */}
            <div className="border-t pt-3 space-y-2">
              <button
                type="button"
                onClick={() => handleIssueRecoveryToken(selectedMember)}
                className="text-xs font-semibold text-teal-700 hover:underline"
              >
                Issue Lost-Phone Recovery Token
              </button>
              {recoveryTokenOutput && (
                <div className="p-2 bg-amber-50 border border-amber-200 rounded text-xs font-mono break-all">
                  Single-use Recovery Token: {recoveryTokenOutput}
                </div>
              )}
            </div>

            {/* Audit History */}
            <div className="border-t pt-3 space-y-2">
              <div className="text-xs font-semibold text-slate-700">Audit History</div>
              {memberAudit.length === 0 ? (
                <div className="text-xs text-slate-400">No audit entries yet.</div>
              ) : (
                <ul className="space-y-1 text-xs text-slate-600 max-h-32 overflow-y-auto">
                  {memberAudit.map((log) => (
                    <li key={log.id} className="flex justify-between">
                      <span className="font-medium">{log.action}</span>
                      <span className="text-slate-400">
                        {new Date(log.created_at).toLocaleString()}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Reject Request Modal */}
      {rejectModalReq && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="bg-white rounded-xl p-6 max-w-md w-full space-y-4">
            <h3 className="font-bold text-slate-900">Reject Membership Request</h3>
            <textarea
              rows={3}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="Provide a clear reason for rejection..."
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRejectModalReq(null)}
                className="px-4 py-2 text-sm rounded border border-slate-300"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRejectRequest}
                disabled={rejectReason.trim().length < 3}
                className="px-4 py-2 text-sm rounded bg-rose-600 text-white font-semibold disabled:opacity-50"
              >
                Confirm Rejection
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Request Corrections Modal */}
      {correctionModalReq && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="bg-white rounded-xl p-6 max-w-md w-full space-y-4">
            <h3 className="font-bold text-slate-900">Request Corrections</h3>
            <textarea
              rows={3}
              value={correctionNotes}
              onChange={(e) => setCorrectionNotes(e.target.value)}
              placeholder="Specify what needs to be corrected or re-uploaded..."
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setCorrectionModalReq(null)}
                className="px-4 py-2 text-sm rounded border border-slate-300"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRequestCorrection}
                disabled={correctionNotes.trim().length < 3}
                className="px-4 py-2 text-sm rounded bg-amber-500 text-white font-semibold disabled:opacity-50"
              >
                Send Correction Request
              </button>
            </div>
          </div>
        </div>
      )}

      {orgId && (
        <>
          <InviteVolunteerDialog
            organizationId={orgId}
            branches={branches}
            isOpen={inviteOpen}
            onClose={() => setInviteOpen(false)}
            onInvited={() => {
              loadAll();
            }}
          />
          <AddVolunteerDialog
            organizationId={orgId}
            branches={branches}
            isOpen={addVolunteerOpen}
            onClose={() => setAddVolunteerOpen(false)}
            onRegistered={(res) => {
              setBanner(res.message);
              loadAll();
            }}
          />
        </>
      )}

      <DocumentPreviewModal
        isOpen={memberGovPreview.open}
        onClose={closeMemberGovPreview}
        fileName={memberGovPreview.fileName}
        mimeType={memberGovPreview.mimeType}
        previewUrl={memberGovPreview.url}
        isLoading={memberGovPreview.loading}
        error={memberGovPreview.error}
        onRetry={() => void openMemberGovIdPreview(memberGovPreview.side)}
      />
    </div>
  );
}
