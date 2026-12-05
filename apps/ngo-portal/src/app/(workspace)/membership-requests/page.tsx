'use client';

import React, { useState, useEffect, useCallback, useMemo } from 'react';
import Link from 'next/link';
import {
  Users,
  ShieldAlert,
  Search,
  RefreshCw,
  CheckCircle2,
  XCircle,
  Clock,
  AlertCircle,
  Briefcase,
  HeartHandshake,
  ArrowRight,
  Info,
} from 'lucide-react';
import {
  type Branch,
  type MembershipRequestDTO,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';

type RoleSectionTab = 'all' | 'volunteer' | 'administrators' | 'operations';
type StatusFilter = 'pending' | 'approved' | 'rejected' | 'all';

const ADMIN_REQUEST_ROLES = new Set(['ngo_hq_admin', 'branch_admin']);
const OPERATIONS_REQUEST_ROLES = new Set([
  'department_operations_manager',
  'finance_manager',
  'needs_officer',
  'field_coordinator',
]);
const OPTIONAL_BRANCH_SCOPE_ROLES = new Set([
  'needs_officer',
  'field_coordinator',
  'department_operations_manager',
  'finance_manager',
  'volunteer',
]);

export default function MembershipRequestsPage() {
  const { organization, refreshOrganization, isLoading: authLoading } = useAuth();
  const { t } = useLanguage();
  const orgId = organization?.id;

  const [requests, setRequests] = useState<MembershipRequestDTO[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [roleTab, setRoleTab] = useState<RoleSectionTab>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('pending');
  const [searchQuery, setSearchQuery] = useState('');
  const [assignedRoleMap, setAssignedRoleMap] = useState<Record<string, string>>({});
  const [assignedBranchMap, setAssignedBranchMap] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [processingRequestId, setProcessingRequestId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null
  );

  // Accessible Reject Modal State (replaces window.prompt)
  const [rejectTarget, setRejectTarget] = useState<MembershipRequestDTO | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [rejectModalError, setRejectModalError] = useState<string | null>(null);

  const roleLabels = useMemo<Record<string, string>>(
    () => ({
      volunteer: t.role_volunteer || 'Volunteer',
      ngo_hq_admin: t.role_ngo_hq_admin || 'NGO HQ Administrator',
      branch_admin: t.role_branch_admin || 'Branch Administrator',
      department_operations_manager:
        t.role_department_operations_manager || 'Department Operations Manager',
      finance_manager: t.role_finance_manager || 'Finance Manager',
      needs_officer: t.role_needs_officer || 'Needs Officer',
      field_coordinator: t.role_field_coordinator || 'Field Coordinator',
      ngo_owner: t.role_ngo_owner || 'NGO Owner',
    }),
    [t]
  );

  const assignableRoles = useMemo(
    () => [
      { code: 'volunteer', label: roleLabels.volunteer },
      { code: 'needs_officer', label: roleLabels.needs_officer },
      { code: 'field_coordinator', label: roleLabels.field_coordinator },
      { code: 'branch_admin', label: roleLabels.branch_admin },
      { code: 'department_operations_manager', label: roleLabels.department_operations_manager },
      { code: 'finance_manager', label: roleLabels.finance_manager },
      { code: 'ngo_hq_admin', label: roleLabels.ngo_hq_admin },
    ],
    [roleLabels]
  );

  const fetchData = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    try {
      const [reqList, branchRes] = await Promise.all([
        apiClient.governance.listMembershipRequests(
          orgId,
          statusFilter === 'all' ? undefined : statusFilter
        ),
        apiClient.organizations.getBranches(orgId, { limit: 100 }).catch(() => ({ items: [] })),
      ]);

      const loadedBranches = branchRes.items || [];
      setBranches(loadedBranches);
      setRequests(reqList);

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
          if (next[r.id] === undefined) {
            next[r.id] =
              r.branch_id || (r.requested_role === 'branch_admin' ? defaultBranchId : '');
          }
        }
        return next;
      });
    } catch (err: any) {
      setFeedback({
        type: 'error',
        message: getSafeUserErrorMessage(
          err,
          t.error_state || 'Failed to load incoming membership applications.'
        ),
      });
    } finally {
      setLoading(false);
    }
  }, [orgId, statusFilter, t.error_state]);

  useEffect(() => {
    if (orgId) {
      fetchData();
    }
  }, [orgId, fetchData]);

  const roleCategoryFor = (req: MembershipRequestDTO): RoleSectionTab => {
    const role = (req.requested_role || '').toLowerCase();
    if (role === 'volunteer') return 'volunteer';
    if (ADMIN_REQUEST_ROLES.has(role)) return 'administrators';
    if (OPERATIONS_REQUEST_ROLES.has(role)) return 'operations';
    return 'all';
  };

  const tabCounts = useMemo(() => {
    let volunteer = 0;
    let administrators = 0;
    let operations = 0;
    for (const req of requests) {
      const cat = roleCategoryFor(req);
      if (cat === 'volunteer') volunteer += 1;
      else if (cat === 'administrators') administrators += 1;
      else if (cat === 'operations') operations += 1;
    }
    return {
      all: requests.length,
      volunteer,
      administrators,
      operations,
    };
  }, [requests]);

  const filteredRequests = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return requests.filter((req) => {
      if (roleTab !== 'all' && roleCategoryFor(req) !== roleTab) {
        return false;
      }
      if (!q) return true;
      return (
        req.applicant_full_name.toLowerCase().includes(q) ||
        req.applicant_email.toLowerCase().includes(q) ||
        (req.applicant_phone || '').toLowerCase().includes(q) ||
        req.requested_role.toLowerCase().includes(q)
      );
    });
  }, [requests, roleTab, searchQuery]);

  const handleApproveRequest = async (req: MembershipRequestDTO) => {
    if (!orgId) return;
    const roleToAssign = assignedRoleMap[req.id] || req.requested_role || 'volunteer';
    const isBranchRequiredRole = roleToAssign === 'branch_admin';
    const isOptionalBranchRole = OPTIONAL_BRANCH_SCOPE_ROLES.has(roleToAssign);
    const chosenBranchId = isBranchRequiredRole
      ? assignedBranchMap[req.id] || branches[0]?.id || ''
      : isOptionalBranchRole
        ? assignedBranchMap[req.id] || ''
        : '';

    if (isBranchRequiredRole && !chosenBranchId) {
      setFeedback({
        type: 'error',
        message: 'Please select a branch before approving a Branch Administrator role.',
      });
      return;
    }

    const useBranchScope = Boolean(chosenBranchId);

    setProcessingRequestId(req.id);
    setFeedback(null);
    try {
      await apiClient.governance.approveMembershipRequest(orgId, req.id, {
        assigned_role: roleToAssign,
        branch_id: useBranchScope ? chosenBranchId : null,
        scope_type: useBranchScope ? 'branch' : 'organization',
        decision_reason: `Approved as ${roleToAssign.replace(/_/g, ' ')}`,
      });
      setFeedback({
        type: 'success',
        message: `${t.membership_approved_success || 'Membership application approved and role granted successfully.'} (${req.applicant_full_name})`,
      });
      await fetchData();
      refreshOrganization().catch(() => {});
    } catch (err: any) {
      setFeedback({
        type: 'error',
        message: getSafeUserErrorMessage(err, 'Failed to approve membership application.'),
      });
    } finally {
      setProcessingRequestId(null);
    }
  };

  const openRejectModal = (req: MembershipRequestDTO) => {
    setRejectTarget(req);
    setRejectReason('');
    setRejectModalError(null);
  };

  const handleConfirmReject = async () => {
    if (!orgId || !rejectTarget) return;
    const trimmed = rejectReason.trim();
    if (trimmed.length < 3) {
      setRejectModalError(
        t.membership_reject_reason_error ||
          'Please provide a rejection reason of at least 3 characters.'
      );
      return;
    }

    setProcessingRequestId(rejectTarget.id);
    setRejectModalError(null);
    setFeedback(null);
    try {
      await apiClient.governance.rejectMembershipRequest(orgId, rejectTarget.id, {
        decision_reason: trimmed,
      });
      const applicantName = rejectTarget.applicant_full_name;
      setRejectTarget(null);
      setRejectReason('');
      setFeedback({
        type: 'success',
        message: `${t.membership_rejected_success || 'Membership application rejected.'} (${applicantName})`,
      });
      await fetchData();
      refreshOrganization().catch(() => {});
    } catch (err: any) {
      setRejectModalError(
        getSafeUserErrorMessage(err, 'Failed to reject membership application.')
      );
    } finally {
      setProcessingRequestId(null);
    }
  };

  const roleTabs: Array<{
    id: RoleSectionTab;
    label: string;
    count: number;
    icon: React.ComponentType<{ className?: string }>;
  }> = [
    {
      id: 'all',
      label: t.membership_tab_all || 'All Applications',
      count: tabCounts.all,
      icon: Users,
    },
    {
      id: 'volunteer',
      label: t.membership_tab_volunteers || 'Volunteers',
      count: tabCounts.volunteer,
      icon: HeartHandshake,
    },
    {
      id: 'administrators',
      label: t.membership_tab_administrators || 'Administrator Requests',
      count: tabCounts.administrators,
      icon: ShieldAlert,
    },
    {
      id: 'operations',
      label: t.membership_tab_operations || 'Operations & Finance',
      count: tabCounts.operations,
      icon: Briefcase,
    },
  ];

  const statusLabels: Record<StatusFilter, string> = {
    pending: t.membership_status_pending || 'Pending Review',
    approved: t.membership_status_approved || 'Approved',
    rejected: t.membership_status_rejected || 'Rejected',
    all: t.membership_status_all || 'All Statuses',
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="membership-requests-page">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {t.membership_title || 'Incoming Membership Applications'}
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            {t.membership_subtitle ||
              'Review join requests from volunteers, operations staff, and administrator applicants for your organization.'}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={fetchData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
          <Link
            href="/administrators"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-teal-200 bg-teal-50 hover:bg-teal-100 text-xs font-semibold text-teal-800 transition-colors"
          >
            <span>{t.nav_administrators || 'Administrators'}</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Governance Separation Notice */}
      <div className="p-4 rounded-xl bg-sky-50 border border-sky-200 text-xs text-sky-950 flex items-start gap-2.5">
        <Info className="w-4 h-4 text-sky-700 shrink-0 mt-0.5" />
        <p>
          {t.membership_governance_notice ||
            'Pending administrator requests remain here until explicitly approved; they do not appear in the active Administrators directory until their role grant is active.'}
        </p>
      </div>

      {feedback && (
        <div
          role={feedback.type === 'error' ? 'alert' : 'status'}
          className={`p-4 rounded-xl border flex items-start space-x-3 text-sm ${
            feedback.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {feedback.type === 'success' ? (
            <CheckCircle2 className="w-5 h-5 flex-shrink-0 mt-0.5 text-emerald-600" />
          ) : (
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5 text-rose-600" />
          )}
          <span>{feedback.message}</span>
        </div>
      )}

      {/* Role-Based Section Tabs */}
      <div
        role="tablist"
        aria-label="Membership application role sections"
        className="grid grid-cols-2 lg:grid-cols-4 gap-3"
      >
        {roleTabs.map((tab) => {
          const Icon = tab.icon;
          const active = roleTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              data-testid={`membership-role-tab-${tab.id}`}
              aria-selected={active}
              onClick={() => setRoleTab(tab.id)}
              className={`p-3.5 rounded-xl border text-left transition-all flex items-center justify-between gap-2 ${
                active
                  ? 'bg-teal-600 border-teal-600 text-white shadow-sm'
                  : 'bg-white border-slate-200 text-slate-800 hover:border-teal-300'
              }`}
            >
              <span className="flex items-center gap-2 min-w-0">
                <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-white' : 'text-teal-600'}`} />
                <span className="text-xs font-bold truncate">{tab.label}</span>
              </span>
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-extrabold shrink-0 ${
                  active ? 'bg-teal-700 text-white' : 'bg-slate-100 text-slate-700'
                }`}
              >
                {tab.count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Status Filter & Search Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={
              t.membership_search_placeholder || 'Search by applicant name, email, or phone...'
            }
            className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(['pending', 'approved', 'rejected', 'all'] as StatusFilter[]).map((st) => (
            <button
              key={st}
              type="button"
              data-testid={`membership-status-filter-${st}`}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                statusFilter === st
                  ? 'bg-slate-900 text-white shadow-sm'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              {statusLabels[st]}
            </button>
          ))}
        </div>
      </div>

      {!authLoading && !orgId && (
        <div className="p-4 rounded-xl border bg-amber-50 border-amber-200 text-amber-900 text-sm">
          Sign in with an approved NGO organization account to review incoming membership applications.
        </div>
      )}

      {/* Applications List */}
      <div
        data-testid="membership-requests-section"
        className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden"
      >
        {loading && requests.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            {t.loading || 'Loading, please wait...'}
          </div>
        ) : filteredRequests.length === 0 ? (
          <div className="p-10 text-center space-y-2" data-testid="membership-requests-empty">
            <Users className="w-8 h-8 text-slate-300 mx-auto" />
            <h2 className="text-sm font-bold text-slate-800">
              {t.membership_empty_title || 'No Matching Membership Applications'}
            </h2>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              {t.membership_empty_desc ||
                'There are currently no incoming membership applications matching your selected role tab and status filter.'}
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-200">
            {filteredRequests.map((req) => {
              const selectedRole = assignedRoleMap[req.id] || req.requested_role || 'volunteer';
              const isBranchRequired = selectedRole === 'branch_admin';
              const allowsBranchScope =
                isBranchRequired || OPTIONAL_BRANCH_SCOPE_ROLES.has(selectedRole);
              const isAdminRoleRequest = ADMIN_REQUEST_ROLES.has(
                (req.requested_role || '').toLowerCase()
              );
              const isHqAdminSelected = selectedRole === 'ngo_hq_admin';

              return (
                <div
                  key={req.id}
                  data-testid={`membership-request-row-${req.id}`}
                  className={`p-5 flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4 transition-colors ${
                    isAdminRoleRequest ? 'bg-amber-50/20 hover:bg-amber-50/40' : 'hover:bg-slate-50/60'
                  }`}
                >
                  <div className="space-y-1.5 flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-slate-900 text-sm">
                        {req.applicant_full_name}
                      </span>
                      <span className="text-xs text-slate-500">({req.applicant_email})</span>
                      {req.applicant_phone && (
                        <span className="text-xs text-slate-500">• {req.applicant_phone}</span>
                      )}

                      {isAdminRoleRequest && (
                        <span
                          data-testid="admin-role-request-badge"
                          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-indigo-800 border border-indigo-200"
                        >
                          <ShieldAlert className="w-3 h-3 text-indigo-600" />
                          <span>{t.membership_admin_role_badge || 'Administrator Role Request'}</span>
                        </span>
                      )}

                      {req.status === 'pending' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                          <Clock className="w-3 h-3" />
                          <span>{t.membership_status_pending || 'Pending Review'}</span>
                        </span>
                      )}
                      {req.status === 'approved' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                          <CheckCircle2 className="w-3 h-3" />
                          <span>
                            {t.membership_status_approved || 'Approved'} (
                            {roleLabels[req.assigned_role || req.requested_role] ||
                              (req.assigned_role || req.requested_role).replace(/_/g, ' ')}
                            )
                          </span>
                        </span>
                      )}
                      {req.status === 'rejected' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-800 border border-rose-200">
                          <XCircle className="w-3 h-3" />
                          <span>{t.membership_status_rejected || 'Rejected'}</span>
                        </span>
                      )}
                    </div>

                    <div className="text-xs text-slate-600 flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span>
                        {t.membership_requested_role || 'Requested Role'}:{' '}
                        <strong className="text-slate-900">
                          {roleLabels[req.requested_role] || req.requested_role.replace(/_/g, ' ')}
                        </strong>
                      </span>
                      {req.branch_name && (
                        <span>
                          • {t.membership_assigned_branch || 'Assigned Branch'}:{' '}
                          <strong>{req.branch_name}</strong>
                        </span>
                      )}
                      <span>• {new Date(req.created_at).toLocaleDateString()}</span>
                    </div>

                    {req.message && (
                      <p className="text-xs text-slate-700 italic bg-slate-50 px-3 py-1.5 rounded-lg border border-slate-200 mt-1">
                        &ldquo;{req.message}&rdquo;
                      </p>
                    )}

                    {req.status === 'pending' && (isAdminRoleRequest || isHqAdminSelected) && (
                      <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200/80 rounded-lg px-2.5 py-1.5 mt-1">
                        {t.membership_owner_approval_note ||
                          'NGO HQ Administrator role grants require approval by an active NGO Owner or Platform Admin.'}
                      </p>
                    )}

                    {req.decision_reason && (
                      <p className="text-xs text-slate-500 mt-1">
                        {t.decision_reason || 'Decision Note'}:{' '}
                        <span className="font-medium text-slate-700">{req.decision_reason}</span>
                      </p>
                    )}
                  </div>

                  {req.status === 'pending' && (
                    <div className="flex flex-wrap items-center gap-2.5 shrink-0">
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
                        {assignableRoles.map((r) => (
                          <option key={r.code} value={r.code}>
                            {r.label}
                          </option>
                        ))}
                      </select>

                      {allowsBranchScope && branches.length > 0 && (
                        <select
                          aria-label={`Assign branch for ${req.applicant_full_name}`}
                          value={
                            isBranchRequired
                              ? assignedBranchMap[req.id] || branches[0]?.id || ''
                              : assignedBranchMap[req.id] ?? ''
                          }
                          onChange={(e) =>
                            setAssignedBranchMap((prev) => ({
                              ...prev,
                              [req.id]: e.target.value,
                            }))
                          }
                          className="text-xs border border-slate-300 rounded-lg px-2.5 py-2 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                        >
                          {!isBranchRequired && (
                            <option value="">Organization-wide (All Branches)</option>
                          )}
                          {branches.map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.name}
                            </option>
                          ))}
                        </select>
                      )}

                      <button
                        type="button"
                        data-testid={`approve-membership-${req.id}`}
                        disabled={processingRequestId === req.id}
                        onClick={() => handleApproveRequest(req)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition-colors disabled:opacity-50"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>
                          {processingRequestId === req.id
                            ? t.membership_approving || 'Approving...'
                            : t.membership_approve_btn || 'Approve Request'}
                        </span>
                      </button>

                      <button
                        type="button"
                        data-testid={`reject-membership-${req.id}`}
                        disabled={processingRequestId === req.id}
                        onClick={() => openRejectModal(req)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 bg-white hover:bg-rose-50 text-rose-700 text-xs font-bold transition-colors disabled:opacity-50"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>{t.membership_reject_btn || 'Reject'}</span>
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Reject Confirmation Modal */}
      {rejectTarget && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="reject-membership-modal"
          className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">
                {t.membership_reject_modal_title || 'Reject Membership Application'}
              </h2>
              <p className="text-xs text-slate-500 mt-1">
                {rejectTarget.applicant_full_name} ({rejectTarget.applicant_email})
              </p>
              <p className="text-xs text-slate-600 mt-2">
                {t.membership_reject_modal_desc ||
                  'Provide a clear reason for declining this membership request. This record is preserved in governance history.'}
              </p>
            </div>

            {rejectModalError && (
              <div
                role="alert"
                className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2"
              >
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{rejectModalError}</span>
              </div>
            )}

            <div className="space-y-1.5">
              <label
                htmlFor="reject-membership-reason"
                className="block text-xs font-semibold text-slate-700"
              >
                {t.membership_reject_reason_label || 'Rejection Reason'}{' '}
                <span className="text-rose-600">*</span>
              </label>
              <textarea
                id="reject-membership-reason"
                rows={3}
                value={rejectReason}
                onChange={(e) => {
                  setRejectModalError(null);
                  setRejectReason(e.target.value);
                }}
                placeholder={
                  t.membership_reject_reason_placeholder ||
                  'Explain why this request is being declined (min 3 characters)...'
                }
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-xs text-slate-900 focus:outline-none focus:ring-2 focus:ring-rose-500"
              />
            </div>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setRejectTarget(null)}
                disabled={processingRequestId === rejectTarget.id}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
              >
                {t.cancel || 'Cancel'}
              </button>
              <button
                type="button"
                data-testid="confirm-reject-membership-btn"
                onClick={handleConfirmReject}
                disabled={processingRequestId === rejectTarget.id}
                className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm disabled:opacity-50"
              >
                {processingRequestId === rejectTarget.id
                  ? t.membership_rejecting || 'Rejecting...'
                  : t.membership_confirm_reject || 'Confirm Rejection'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
