'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import type {
  AdministratorDTO,
  Branch,
  MembershipRequestDTO,
} from '@unitecare/api-client';
import {
  UserPlus,
  Search,
  Filter,
  Shield,
  Trash2,
  AlertCircle,
  Building,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Clock,
  Users,
} from 'lucide-react';
import { InviteAdministratorDialog } from '@/components/InviteAdministratorDialog';

const ASSIGNABLE_ROLES = [
  { code: 'volunteer', label: 'Volunteer / Member (Org-wide)' },
  { code: 'branch_admin', label: 'Branch Administrator (Branch Scope)' },
  { code: 'department_operations_manager', label: 'Operations Manager (Org-wide)' },
  { code: 'finance_manager', label: 'Finance Manager (Org-wide)' },
  { code: 'ngo_hq_admin', label: 'HQ Administrator (Org-wide)' },
];

export default function AdministratorsPage() {
  const { organization, isLoading: authLoading } = useAuth();
  const orgId = organization?.id;

  const [administrators, setAdministrators] = useState<AdministratorDTO[]>([]);
  const [membershipRequests, setMembershipRequests] = useState<MembershipRequestDTO[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'organization' | 'branch'>('all');
  const [requestStatusFilter, setRequestStatusFilter] = useState<string>('pending');
  const [assignedRoleMap, setAssignedRoleMap] = useState<Record<string, string>>({});
  const [assignedBranchMap, setAssignedBranchMap] = useState<Record<string, string>>({});
  const [processingRequestId, setProcessingRequestId] = useState<string | null>(null);
  const [isInviteDialogOpen, setIsInviteDialogOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null,
  );
  const [revokingGrantId, setRevokingGrantId] = useState<string | null>(null);

  const fetchAdministrators = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    try {
      const [data, branchRes, reqList] = await Promise.all([
        apiClient.governance.listAdministrators(
          orgId,
          'active',
          scopeFilter === 'all' ? undefined : scopeFilter,
        ),
        apiClient.organizations.getBranches(orgId, { limit: 100 }).catch(() => ({ items: [] })),
        apiClient.governance
          .listMembershipRequests(
            orgId,
            requestStatusFilter === 'all' ? undefined : requestStatusFilter,
          )
          .catch(() => [] as MembershipRequestDTO[]),
      ]);
      setAdministrators(data);
      const loadedBranches = branchRes.items || [];
      setBranches(loadedBranches);
      setMembershipRequests(reqList);

      const defaultBranchId = loadedBranches[0]?.id || '';
      setAssignedRoleMap((prev) => {
        const next = { ...prev };
        for (const r of reqList) {
          if (!next[r.id]) next[r.id] = r.requested_role || 'volunteer';
        }
        return next;
      });
      setAssignedBranchMap((prev) => {
        const next = { ...prev };
        for (const r of reqList) {
          if (!next[r.id]) next[r.id] = r.branch_id || defaultBranchId;
        }
        return next;
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load administrators directory.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setLoading(false);
    }
  }, [orgId, scopeFilter, requestStatusFilter]);

  useEffect(() => {
    if (orgId) {
      fetchAdministrators();
    }
  }, [orgId, fetchAdministrators]);

  const handleApproveRequest = async (req: MembershipRequestDTO) => {
    if (!orgId) return;
    const roleToAssign = assignedRoleMap[req.id] || req.requested_role || 'volunteer';
    const isBranchRole = roleToAssign === 'branch_admin';
    const branchToAssign = isBranchRole ? assignedBranchMap[req.id] || branches[0]?.id : undefined;

    if (isBranchRole && !branchToAssign) {
      setFeedback({
        type: 'error',
        message: 'Please select a branch before approving a Branch Administrator role.',
      });
      return;
    }

    setProcessingRequestId(req.id);
    setFeedback(null);
    try {
      await apiClient.governance.approveMembershipRequest(orgId, req.id, {
        assigned_role: roleToAssign,
        branch_id: branchToAssign || null,
        scope_type: isBranchRole ? 'branch' : 'organization',
        decision_reason: `Approved as ${roleToAssign.replace(/_/g, ' ')}`,
      });
      setFeedback({
        type: 'success',
        message: `Approved membership request for ${req.applicant_full_name} (${req.applicant_email}).`,
      });
      await fetchAdministrators();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : 'Failed to approve membership request.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setProcessingRequestId(null);
    }
  };

  const handleRejectRequest = async (req: MembershipRequestDTO) => {
    if (!orgId) return;
    const reason = prompt(
      `Enter reason for rejecting ${req.applicant_full_name}'s membership request:`,
      'Position requirements not met at this time.',
    );
    if (!reason || reason.trim().length < 3) return;

    setProcessingRequestId(req.id);
    setFeedback(null);
    try {
      await apiClient.governance.rejectMembershipRequest(orgId, req.id, {
        decision_reason: reason.trim(),
      });
      setFeedback({
        type: 'success',
        message: `Rejected membership request for ${req.applicant_full_name}.`,
      });
      await fetchAdministrators();
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : 'Failed to reject membership request.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setProcessingRequestId(null);
    }
  };

  const handleRevoke = async (admin: AdministratorDTO) => {
    if (!orgId) return;
    if (admin.isOwner) {
      alert('NGO Owners cannot be directly revoked from this view. Use the Ownership Workspace.');
      return;
    }

    const displayName = admin.fullName || admin.full_name || admin.name || admin.email || admin.userId;
    const confirmRevoke = confirm(
      `Are you sure you want to revoke ${admin.roleCode.replace(/_/g, ' ')} permissions for ${displayName}?`,
    );
    if (!confirmRevoke) return;

    setRevokingGrantId(admin.grantId);
    setFeedback(null);

    try {
      await apiClient.governance.revokeAdministrator(
        orgId,
        admin.userId,
        admin.roleCode,
        admin.scopeType,
        admin.scopeId,
      );
      setFeedback({
        type: 'success',
        message: `Successfully revoked role permissions for ${displayName}.`,
      });
      setAdministrators((prev) => prev.filter((a) => a.grantId !== admin.grantId));
    } catch (err: unknown) {
      const errorMsg =
        err instanceof Error ? err.message : 'Failed to revoke administrator permissions.';
      setFeedback({ type: 'error', message: errorMsg });
    } finally {
      setRevokingGrantId(null);
    }
  };

  const filteredAdmins = administrators.filter((admin) => {
    const fullName = admin.fullName || admin.full_name || admin.name || '';
    const matchesSearch =
      fullName.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (admin.email?.toLowerCase() || '').includes(searchQuery.toLowerCase()) ||
      admin.roleCode.toLowerCase().includes(searchQuery.toLowerCase());

    const matchesScope =
      scopeFilter === 'all' || admin.scopeType.toLowerCase() === scopeFilter;

    return matchesSearch && matchesScope;
  });

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Administrators & Membership</h1>
          <p className="text-sm text-slate-500 mt-1">
            Manage authorized administrators, review incoming NGO membership requests, and assign roles.
          </p>
        </div>
        <button
          onClick={() => setIsInviteDialogOpen(true)}
          className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-medium text-sm shadow-sm transition-colors"
        >
          <UserPlus className="w-4 h-4" />
          <span>Invite Administrator</span>
        </button>
      </div>

      {feedback && (
        <div
          className={`p-4 rounded-xl border flex items-start space-x-3 text-sm ${
            feedback.type === 'success'
              ? 'bg-teal-50 border-teal-200 text-teal-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          <span>{feedback.message}</span>
        </div>
      )}

      {/* Membership Requests Review Section (Path A) */}
      {orgId && (
        <div
          data-testid="membership-requests-section"
          className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
        >
          <div className="px-5 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-slate-50/60">
            <div className="flex items-center space-x-2.5">
              <Users className="w-5 h-5 text-teal-600" />
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Incoming NGO Membership Applications
                </h2>
                <p className="text-xs text-slate-500">
                  Review people who applied to join your NGO and confirm their assigned role.
                </p>
              </div>
            </div>
            <div className="flex items-center space-x-2">
              {(['pending', 'approved', 'rejected', 'all'] as const).map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setRequestStatusFilter(st)}
                  className={`px-3 py-1 rounded-lg text-xs font-semibold capitalize transition-colors ${
                    requestStatusFilter === st
                      ? 'bg-teal-600 text-white shadow-sm'
                      : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
          </div>

          {membershipRequests.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">
              No {requestStatusFilter === 'all' ? '' : requestStatusFilter} membership requests found.
            </div>
          ) : (
            <div className="divide-y divide-slate-200">
              {membershipRequests.map((req) => {
                const selectedRole = assignedRoleMap[req.id] || req.requested_role || 'volunteer';
                const isBranchScoped = selectedRole === 'branch_admin';
                return (
                  <div
                    key={req.id}
                    data-testid={`membership-request-row-${req.id}`}
                    className="p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 hover:bg-slate-50/50 transition-colors"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-slate-900 text-sm">
                          {req.applicant_full_name}
                        </span>
                        <span className="text-xs text-slate-500">({req.applicant_email})</span>
                        {req.applicant_phone && (
                          <span className="text-xs text-slate-500">• {req.applicant_phone}</span>
                        )}
                        {req.status === 'pending' && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                            <Clock className="w-3 h-3" />
                            <span>Pending Review</span>
                          </span>
                        )}
                        {req.status === 'approved' && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                            <CheckCircle2 className="w-3 h-3" />
                            <span>Approved ({(req.assigned_role || req.requested_role).replace(/_/g, ' ')})</span>
                          </span>
                        )}
                        {req.status === 'rejected' && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-800 border border-rose-200">
                            <XCircle className="w-3 h-3" />
                            <span>Rejected</span>
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-600">
                        Requested Role:{' '}
                        <strong className="capitalize">
                          {req.requested_role.replace(/_/g, ' ')}
                        </strong>{' '}
                        • Applied {new Date(req.created_at).toLocaleDateString()}
                      </div>
                      {req.message && (
                        <p className="text-xs text-slate-600 italic bg-slate-50 px-3 py-1.5 rounded-lg border border-slate-200 mt-1">
                          &quot;{req.message}&quot;
                        </p>
                      )}
                      {req.decision_reason && (
                        <p className="text-xs text-slate-500 mt-1">
                          Decision Note: <span className="font-medium">{req.decision_reason}</span>
                        </p>
                      )}
                    </div>

                    {req.status === 'pending' && (
                      <div className="flex flex-wrap items-center gap-2.5">
                        <select
                          aria-label={`Assign role for ${req.applicant_full_name}`}
                          value={selectedRole}
                          onChange={(e) =>
                            setAssignedRoleMap((prev) => ({
                              ...prev,
                              [req.id]: e.target.value,
                            }))
                          }
                          className="text-xs border border-slate-300 rounded-lg px-2.5 py-2 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                        >
                          {ASSIGNABLE_ROLES.map((r) => (
                            <option key={r.code} value={r.code}>
                              {r.label}
                            </option>
                          ))}
                        </select>

                        {isBranchScoped && branches.length > 0 && (
                          <select
                            aria-label={`Assign branch for ${req.applicant_full_name}`}
                            value={assignedBranchMap[req.id] || branches[0]?.id || ''}
                            onChange={(e) =>
                              setAssignedBranchMap((prev) => ({
                                ...prev,
                                [req.id]: e.target.value,
                              }))
                            }
                            className="text-xs border border-slate-300 rounded-lg px-2.5 py-2 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          >
                            {branches.map((b) => (
                              <option key={b.id} value={b.id}>
                                {b.name}
                              </option>
                            ))}
                          </select>
                        )}

                        <button
                          type="button"
                          disabled={processingRequestId === req.id}
                          onClick={() => handleApproveRequest(req)}
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition-colors disabled:opacity-50"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Approve</span>
                        </button>

                        <button
                          type="button"
                          disabled={processingRequestId === req.id}
                          onClick={() => handleRejectRequest(req)}
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 bg-white hover:bg-rose-50 text-rose-700 text-xs font-bold transition-colors disabled:opacity-50"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Reject</span>
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Filters & Search */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="relative w-full md:w-80">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Search by name, email, or role..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-900"
          />
        </div>

        <div className="flex items-center space-x-3 w-full md:w-auto">
          <div className="flex items-center space-x-1.5 text-xs font-semibold text-slate-500 uppercase tracking-wider">
            <Filter className="w-3.5 h-3.5" />
            <span>Scope:</span>
          </div>
          <div className="flex rounded-lg border border-slate-300 p-0.5 bg-slate-50 text-xs">
            <button
              onClick={() => setScopeFilter('all')}
              className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
                scopeFilter === 'all'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              All Scopes
            </button>
            <button
              onClick={() => setScopeFilter('organization')}
              className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
                scopeFilter === 'organization'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              HQ / Org Scope
            </button>
            <button
              onClick={() => setScopeFilter('branch')}
              className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
                scopeFilter === 'branch'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Branch Scope
            </button>
          </div>

          <button
            onClick={fetchAdministrators}
            disabled={loading}
            className="p-2 border border-slate-300 rounded-lg hover:bg-slate-50 text-slate-600 transition-colors"
            title="Refresh Directory"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-teal-600' : ''}`} />
          </button>
        </div>
      </div>

      {!authLoading && !orgId && (
        <div className="p-4 rounded-xl border bg-amber-50 border-amber-200 text-amber-900 text-sm">
          Sign in with an approved NGO organization account to view and manage administrators.
        </div>
      )}

      {/* Administrators Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase tracking-wider">
                <th className="py-3.5 px-5">Administrator</th>
                <th className="py-3.5 px-5">Role</th>
                <th className="py-3.5 px-5">Scope / Branch</th>
                <th className="py-3.5 px-5">Appointed Date</th>
                <th className="py-3.5 px-5">Status</th>
                <th className="py-3.5 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filteredAdmins.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-slate-500">
                    No administrators found matching the criteria.
                  </td>
                </tr>
              ) : (
                filteredAdmins.map((admin) => {
                  const displayName =
                    admin.fullName || admin.full_name || admin.name || admin.email || 'Unnamed';
                  return (
                    <tr key={admin.grantId} className="hover:bg-slate-50/60 transition-colors">
                      <td className="py-4 px-5">
                        <div className="flex items-center space-x-3">
                          <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 text-slate-700 flex items-center justify-center font-bold text-xs">
                            {displayName.substring(0, 2).toUpperCase()}
                          </div>
                          <div>
                            <p className="font-semibold text-slate-900">{displayName}</p>
                            <p className="text-xs text-slate-500">{admin.email || admin.userId}</p>
                          </div>
                        </div>
                      </td>

                      <td className="py-4 px-5">
                        <div className="flex items-center space-x-1.5">
                          {admin.isOwner && <Shield className="w-4 h-4 text-amber-600" />}
                          <span className="font-medium text-slate-800 capitalize">
                            {admin.roleCode.replace(/_/g, ' ')}
                          </span>
                        </div>
                      </td>

                      <td className="py-4 px-5">
                        <div className="flex items-center space-x-1.5">
                          <Building className="w-3.5 h-3.5 text-slate-400" />
                          <span className="text-xs font-medium text-slate-700">
                            {admin.scopeType === 'organization'
                              ? 'Headquarters (Org-wide)'
                              : branches.find((b) => b.id === admin.branchId)?.name ||
                                'Branch Scoped'}
                          </span>
                        </div>
                      </td>

                      <td className="py-4 px-5 text-xs text-slate-500">
                        {new Date(admin.grantedAt).toLocaleDateString(undefined, {
                          year: 'numeric',
                          month: 'short',
                          day: 'numeric',
                        })}
                      </td>

                      <td className="py-4 px-5">
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          Active
                        </span>
                      </td>

                      <td className="py-4 px-5 text-right">
                        {admin.isOwner ? (
                          <span className="text-xs font-medium text-slate-400 italic">
                            Protected Owner
                          </span>
                        ) : (
                          <button
                            onClick={() => handleRevoke(admin)}
                            disabled={revokingGrantId === admin.grantId}
                            className="p-1.5 rounded-lg text-rose-600 hover:bg-rose-50 transition-colors"
                            title="Revoke Administrator"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Invite Dialog */}
      <InviteAdministratorDialog
        isOpen={isInviteDialogOpen}
        onClose={() => setIsInviteDialogOpen(false)}
        onSuccess={() => {
          fetchAdministrators();
        }}
      />
    </div>
  );
}
