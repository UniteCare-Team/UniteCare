'use client';

import React, { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  ArrowRightLeft,
  CheckCircle2,
  ClipboardList,
  History,
  Loader2,
  Plus,
  RefreshCw,
  UserCheck,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ActiveNeedItem,
  type Branch,
  type MemberAuditLogDTO,
  type MemberSummaryDTO,
  type NeedUrgency,
  type VolunteerAssignmentStatus,
  type VolunteerTaskAssignmentDTO,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

const STATUS_BADGE: Record<VolunteerAssignmentStatus, { label: string; cls: string }> = {
  pending_acceptance: {
    label: 'Pending Acceptance',
    cls: 'bg-amber-50 text-amber-900 border-amber-200',
  },
  accepted: {
    label: 'Accepted',
    cls: 'bg-teal-50 text-teal-800 border-teal-200',
  },
  in_progress: {
    label: 'In Progress',
    cls: 'bg-sky-50 text-sky-800 border-sky-200',
  },
  completed: {
    label: 'Completed',
    cls: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  },
  declined: {
    label: 'Declined',
    cls: 'bg-slate-100 text-slate-700 border-slate-300',
  },
  cancelled: {
    label: 'Cancelled',
    cls: 'bg-rose-50 text-rose-800 border-rose-200',
  },
};

function formatDate(val?: string | null): string {
  if (!val) return '—';
  const d = new Date(val);
  return Number.isNaN(d.getTime()) ? val : d.toLocaleString();
}

function VolunteerAssignmentsContent() {
  const { organization } = useAuth();
  const searchParams = useSearchParams();
  const initialNeedId = searchParams?.get('need_id') || '';
  const initialCollabId = searchParams?.get('collaboration_id') || '';

  const [assignments, setAssignments] = useState<VolunteerTaskAssignmentDTO[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [canManage, setCanManage] = useState(false);
  const [activeNeeds, setActiveNeeds] = useState<ActiveNeedItem[]>([]);
  const [volunteers, setVolunteers] = useState<MemberSummaryDTO[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);

  const [needFilter, setNeedFilter] = useState(initialNeedId);
  const [branchFilter, setBranchFilter] = useState('');
  const [volunteerFilter, setVolunteerFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  // Create form state
  const [showCreate, setShowCreate] = useState(Boolean(initialNeedId));
  const [selectedNeedId, setSelectedNeedId] = useState(initialNeedId);
  const [selectedCollabId, setSelectedCollabId] = useState(initialCollabId);
  const [selectedVolunteerId, setSelectedVolunteerId] = useState('');
  const [selectedBranchId, setSelectedBranchId] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [instructions, setInstructions] = useState('');
  const [urgency, setUrgency] = useState<NeedUrgency>('medium');

  // Cancel / Reassign / History modals
  const [cancelTarget, setCancelTarget] = useState<VolunteerTaskAssignmentDTO | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [reassignTarget, setReassignTarget] = useState<VolunteerTaskAssignmentDTO | null>(null);
  const [reassignVolunteerId, setReassignVolunteerId] = useState('');
  const [reassignReason, setReassignReason] = useState('');
  const [historyTarget, setHistoryTarget] = useState<VolunteerTaskAssignmentDTO | null>(null);
  const [auditHistory, setAuditHistory] = useState<MemberAuditLogDTO[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  const orgId = organization?.id || '';

  const loadReferenceData = useCallback(async () => {
    if (!orgId) return;
    try {
      const [activeRes, membersRes, branchesRes] = await Promise.all([
        apiClient.needs.listActive({ limit: 50 }).catch(() => ({ items: [] })),
        apiClient.members
          .list(orgId, { status: 'active', page_size: 100 })
          .catch(() => ({ items: [] })),
        apiClient.branches.list({ organization_id: orgId, limit: 100 }).catch(() => ({ items: [] })),
      ]);
      setActiveNeeds(activeRes.items || []);
      setVolunteers(
        (membersRes.items || []).filter(
          (m: MemberSummaryDTO) =>
            m.status === 'active' &&
            (m.role_code === 'volunteer' || m.role_code === 'field_coordinator')
        )
      );
      setBranches(branchesRes.items || []);
    } catch {
      // Reference loading errors fall back gracefully
    }
  }, [orgId]);

  const loadAssignments = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.members.listOrganizationAssignments(orgId, {
        need_id: needFilter || undefined,
        branch_id: branchFilter || undefined,
        assigned_user_id: volunteerFilter || undefined,
        status: statusFilter !== 'all' ? statusFilter : undefined,
      });
      setAssignments(res.items || []);
      setCounts(res.counts_by_status || {});
      setCanManage(Boolean(res.can_manage_assignments));
    } catch (err) {
      setError(
        getSafeUserErrorMessage(err, 'Unable to load volunteer assignments right now.')
      );
    } finally {
      setLoading(false);
    }
  }, [orgId, needFilter, branchFilter, volunteerFilter, statusFilter]);

  useEffect(() => {
    void loadReferenceData();
  }, [loadReferenceData]);

  useEffect(() => {
    void loadAssignments();
  }, [loadAssignments]);

  const eligibleActiveNeeds = useMemo(
    () =>
      activeNeeds.filter(
        (n) =>
          n.collaboration.status === 'accepted' ||
          n.collaboration.status === 'in_progress'
      ),
    [activeNeeds]
  );

  const handleCreateAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orgId || !selectedVolunteerId || title.trim().length < 3 || description.trim().length < 10) {
      setError('Select an active volunteer and provide a title (3+ chars) and task description (10+ chars).');
      return;
    }
    setBusy(true);
    setError(null);
    setBanner(null);
    try {
      const matchedActive = eligibleActiveNeeds.find(
        (n) => n.need.id === selectedNeedId
      );
      await apiClient.members.createOrganizationAssignment(orgId, {
        assigned_user_id: selectedVolunteerId,
        need_id: selectedNeedId || null,
        collaboration_id:
          selectedCollabId || matchedActive?.collaboration.id || null,
        branch_id: selectedBranchId || null,
        title: title.trim(),
        description: description.trim(),
        instructions: instructions.trim() || null,
        urgency,
      });
      setBanner('Volunteer assignment dispatched and logged.');
      setTitle('');
      setDescription('');
      setInstructions('');
      setShowCreate(false);
      await loadAssignments();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to create volunteer assignment.'));
    } finally {
      setBusy(false);
    }
  };

  const handleCancelAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orgId || !cancelTarget) return;
    if (cancelReason.trim().length < 5) {
      setError('Please enter a cancellation reason of at least 5 characters.');
      return;
    }
    setBusy(true);
    setError(null);
    setBanner(null);
    try {
      await apiClient.members.cancelOrganizationAssignment(orgId, cancelTarget.id, {
        reason: cancelReason.trim(),
      });
      setCancelTarget(null);
      setCancelReason('');
      setBanner('Assignment cancelled and audit record saved.');
      await loadAssignments();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to cancel assignment.'));
    } finally {
      setBusy(false);
    }
  };

  const handleReassignAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orgId || !reassignTarget || !reassignVolunteerId) return;
    if (reassignReason.trim().length < 5) {
      setError('Please enter a reassignment reason of at least 5 characters.');
      return;
    }
    setBusy(true);
    setError(null);
    setBanner(null);
    try {
      await apiClient.members.reassignOrganizationAssignment(orgId, reassignTarget.id, {
        new_assigned_user_id: reassignVolunteerId,
        reason: reassignReason.trim(),
      });
      setReassignTarget(null);
      setReassignVolunteerId('');
      setReassignReason('');
      setBanner('Volunteer reassigned cleanly while preserving prior assignment history.');
      await loadAssignments();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to reassign volunteer.'));
    } finally {
      setBusy(false);
    }
  };

  const handleOpenHistory = async (item: VolunteerTaskAssignmentDTO) => {
    if (!orgId) return;
    setHistoryTarget(item);
    setHistoryLoading(true);
    setAuditHistory([]);
    try {
      const detail = await apiClient.members.getOrganizationAssignment(orgId, item.id);
      setAuditHistory(detail.audit_history || []);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load assignment audit history.'));
    } finally {
      setHistoryLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="volunteer-assignments-page">
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <ClipboardList className="w-5 h-5 text-teal-600" />
            <h1 className="text-2xl font-bold text-slate-900">Volunteer Assignments</h1>
          </div>
          <p className="text-sm text-slate-500">
            Coordinate field tasks linked to accepted NGO commitments. Volunteer completion reports task execution only and does not verify community delivery.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void loadAssignments()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          {canManage && (
            <button
              type="button"
              data-testid="toggle-create-assignment-btn"
              onClick={() => setShowCreate((prev) => !prev)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{showCreate ? 'Close Dispatch Form' : 'Dispatch Assignment'}</span>
            </button>
          )}
        </div>
      </div>

      {banner && (
        <div
          role="status"
          data-testid="assignments-success-banner"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center gap-2 text-xs text-emerald-900 font-medium"
        >
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{banner}</span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          data-testid="assignments-error-banner"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex items-center gap-2 text-xs text-rose-900 font-medium"
        >
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Create Assignment Form */}
      {showCreate && canManage && (
        <form
          onSubmit={handleCreateAssignment}
          data-testid="create-assignment-form"
          className="bg-white rounded-2xl border border-teal-200 p-6 shadow-sm space-y-4"
        >
          <h2 className="text-base font-bold text-slate-900">
            Dispatch Volunteer Assignment
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
            <label className="space-y-1">
              <span className="font-semibold text-slate-700">Active Commitment / Need</span>
              <select
                data-testid="assign-need-select"
                value={selectedNeedId}
                onChange={(e) => {
                  const nid = e.target.value;
                  setSelectedNeedId(nid);
                  const found = eligibleActiveNeeds.find((n) => n.need.id === nid);
                  setSelectedCollabId(found?.collaboration.id || '');
                  if (found?.collaboration.branch_id) {
                    setSelectedBranchId(found.collaboration.branch_id);
                  }
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">General NGO Task (No Need linked)</option>
                {eligibleActiveNeeds.map((item) => (
                  <option key={item.collaboration.id} value={item.need.id}>
                    {item.need.title} ({item.collaboration.status})
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="font-semibold text-slate-700">Active Volunteer *</span>
              <select
                required
                data-testid="assign-volunteer-select"
                value={selectedVolunteerId}
                onChange={(e) => setSelectedVolunteerId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">Select active volunteer...</option>
                {volunteers.map((v) => (
                  <option key={v.id} value={v.user_id}>
                    {v.full_name || v.member_code} ({v.branch_name || 'Org-wide'})
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1">
              <span className="font-semibold text-slate-700">Branch Scope</span>
              <select
                data-testid="assign-branch-select"
                value={selectedBranchId}
                onChange={(e) => setSelectedBranchId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">Auto-resolve from volunteer/commitment</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 md:col-span-2">
              <span className="font-semibold text-slate-700">Assignment Title *</span>
              <input
                type="text"
                required
                data-testid="assign-title-input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Ward 4 Drinking Water Distribution Support"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </label>

            <label className="space-y-1">
              <span className="font-semibold text-slate-700">Urgency</span>
              <select
                value={urgency}
                onChange={(e) => setUrgency(e.target.value as NeedUrgency)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </label>

            <label className="space-y-1 md:col-span-3">
              <span className="font-semibold text-slate-700">Task Description *</span>
              <textarea
                rows={2}
                required
                data-testid="assign-description-input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe non-sensitive operational task expectations..."
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </label>

            <label className="space-y-1 md:col-span-3">
              <span className="font-semibold text-slate-700">Instructions (Optional)</span>
              <input
                type="text"
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                placeholder="Reporting point or check-in instructions (no beneficiary PII)..."
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </label>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              data-testid="submit-create-assignment-btn"
              className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
            >
              {busy ? 'Dispatching...' : 'Create & Dispatch Assignment'}
            </button>
          </div>
        </form>
      )}

      {/* Filters & Status Tabs */}
      <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap gap-2">
          {(
            [
              ['all', 'All'],
              ['pending_acceptance', 'Pending Acceptance'],
              ['accepted', 'Accepted'],
              ['in_progress', 'In Progress'],
              ['completed', 'Completed'],
              ['declined', 'Declined'],
              ['cancelled', 'Cancelled'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              data-testid={`assignments-status-tab-${key}`}
              onClick={() => setStatusFilter(key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                statusFilter === key
                  ? 'bg-teal-700 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              {label}
              {key !== 'all' && counts[key] != null ? ` (${counts[key]})` : ''}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <select
            aria-label="Filter by Need"
            value={needFilter}
            onChange={(e) => setNeedFilter(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 bg-white"
          >
            <option value="">All Needs</option>
            {activeNeeds.map((item) => (
              <option key={item.need.id} value={item.need.id}>
                {item.need.title}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Branch"
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 bg-white"
          >
            <option value="">All Branches</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by Volunteer"
            value={volunteerFilter}
            onChange={(e) => setVolunteerFilter(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 bg-white"
          >
            <option value="">All Volunteers</option>
            {volunteers.map((v) => (
              <option key={v.id} value={v.user_id}>
                {v.full_name || v.member_code}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Assignment List */}
      <div className="space-y-3">
        {loading ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-10 flex flex-col items-center text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
            <span className="text-xs">Loading volunteer assignments...</span>
          </div>
        ) : assignments.length === 0 ? (
          <div
            data-testid="assignments-empty-state"
            className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-500"
          >
            No volunteer assignments match the current filters.
          </div>
        ) : (
          assignments.map((item) => {
            const st = STATUS_BADGE[item.status] || STATUS_BADGE.pending_acceptance;
            const canMutate =
              canManage &&
              (item.status === 'pending_acceptance' ||
                item.status === 'accepted' ||
                item.status === 'in_progress');
            return (
              <div
                key={item.id}
                data-testid={`assignment-card-${item.id}`}
                className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-bold text-slate-900">{item.title}</h3>
                      <span className={`px-2.5 py-0.5 rounded-full font-semibold border ${st.cls}`}>
                        {st.label}
                      </span>
                      {item.reassigned_from_assignment_id && (
                        <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-800 border border-indigo-200 font-semibold">
                          Reassigned
                        </span>
                      )}
                    </div>
                    <p className="text-slate-600">{item.description}</p>
                  </div>

                  <div className="text-right text-[11px] text-slate-500 space-y-0.5">
                    <p className="font-semibold text-slate-800 flex items-center justify-end gap-1">
                      <UserCheck className="w-3.5 h-3.5 text-teal-600" />
                      <span>
                        {item.assigned_user_name || item.assigned_user_id}
                        {item.assigned_member_code ? ` (${item.assigned_member_code})` : ''}
                      </span>
                    </p>
                    <p>{item.branch_name || 'Organization-wide'}</p>
                    <p>Progress: {item.progress_percent}%</p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-500 pt-1 border-t border-slate-100">
                  {item.need_id && (
                    <Link
                      href={`/needs/${item.need_id}`}
                      className="text-teal-700 font-semibold hover:underline"
                    >
                      Need: {item.need_title || item.need_id}
                    </Link>
                  )}
                  <span>Dispatched: {formatDate(item.created_at)}</span>
                  {item.accepted_at && <span>Accepted: {formatDate(item.accepted_at)}</span>}
                  {item.completed_at && <span>Completed: {formatDate(item.completed_at)}</span>}
                  {item.cancellation_reason && (
                    <span className="text-rose-700 font-medium">
                      Cancellation reason: {item.cancellation_reason}
                    </span>
                  )}
                  {item.reassignment_reason && (
                    <span className="text-indigo-700 font-medium">
                      Reassignment reason: {item.reassignment_reason}
                    </span>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    data-testid={`assignment-history-btn-${item.id}`}
                    onClick={() => void handleOpenHistory(item)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-semibold text-slate-700"
                  >
                    <History className="w-3.5 h-3.5" />
                    <span>History</span>
                  </button>
                  {canMutate && (
                    <>
                      <button
                        type="button"
                        data-testid={`assignment-reassign-btn-${item.id}`}
                        onClick={() => {
                          setReassignTarget(item);
                          setReassignVolunteerId('');
                          setReassignReason('');
                        }}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-indigo-300 bg-indigo-50 hover:bg-indigo-100 font-semibold text-indigo-800"
                      >
                        <ArrowRightLeft className="w-3.5 h-3.5" />
                        <span>Reassign Volunteer</span>
                      </button>
                      <button
                        type="button"
                        data-testid={`assignment-cancel-btn-${item.id}`}
                        onClick={() => {
                          setCancelTarget(item);
                          setCancelReason('');
                        }}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 font-semibold text-rose-800"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Cancel Assignment</span>
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Cancel Modal */}
      {cancelTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleCancelAssignment}
            className="bg-white rounded-2xl border border-slate-200 max-w-md w-full p-6 space-y-4 shadow-xl text-xs"
          >
            <h2 className="text-base font-bold text-slate-900">
              Cancel Assignment: {cancelTarget.title}
            </h2>
            <p className="text-slate-600">
              Cancelling unlocks the volunteer’s availability if no other active tasks remain and records an immutable audit event.
            </p>
            <input
              type="text"
              required
              data-testid="cancel-assignment-reason-input"
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Provide cancellation reason (min 5 characters)..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setCancelTarget(null)}
                className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
              >
                Keep Assignment
              </button>
              <button
                type="submit"
                disabled={busy}
                data-testid="confirm-cancel-assignment-btn"
                className="px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold"
              >
                Confirm Cancel
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Reassign Modal */}
      {reassignTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleReassignAssignment}
            className="bg-white rounded-2xl border border-slate-200 max-w-md w-full p-6 space-y-4 shadow-xl text-xs"
          >
            <h2 className="text-base font-bold text-slate-900">
              Reassign Volunteer: {reassignTarget.title}
            </h2>
            <p className="text-slate-600">
              Preserves the previous assignment as cancelled with lineage and dispatches a new pending assignment to the replacement volunteer.
            </p>
            <select
              required
              data-testid="reassign-volunteer-select"
              value={reassignVolunteerId}
              onChange={(e) => setReassignVolunteerId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
            >
              <option value="">Select replacement volunteer...</option>
              {volunteers
                .filter((v) => v.user_id !== reassignTarget.assigned_user_id)
                .map((v) => (
                  <option key={v.id} value={v.user_id}>
                    {v.full_name || v.member_code} ({v.branch_name || 'Org-wide'})
                  </option>
                ))}
            </select>
            <input
              type="text"
              required
              data-testid="reassign-reason-input"
              value={reassignReason}
              onChange={(e) => setReassignReason(e.target.value)}
              placeholder="Provide reassignment reason (min 5 characters)..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReassignTarget(null)}
                className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                data-testid="confirm-reassign-assignment-btn"
                className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
              >
                Confirm Reassign
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Audit History Modal */}
      {historyTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl border border-slate-200 max-w-lg w-full p-6 space-y-4 shadow-xl text-xs">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">
                Assignment Audit History
              </h2>
              <button
                type="button"
                onClick={() => setHistoryTarget(null)}
                className="px-2.5 py-1 rounded border border-slate-300 text-slate-700 font-semibold"
              >
                Close
              </button>
            </div>
            {historyLoading ? (
              <p className="text-slate-500">Loading audit records...</p>
            ) : auditHistory.length === 0 ? (
              <p className="text-slate-500">No audit entries found for this assignment.</p>
            ) : (
              <ul className="space-y-2 max-h-80 overflow-y-auto">
                {auditHistory.map((ev) => (
                  <li
                    key={ev.id}
                    data-testid={`assignment-audit-row-${ev.action}`}
                    className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1"
                  >
                    <div className="flex justify-between font-semibold text-slate-800">
                      <span>{ev.action.replace(/_/g, ' ')}</span>
                      <span className="text-[11px] text-slate-400">
                        {formatDate(ev.created_at)}
                      </span>
                    </div>
                    {ev.details && typeof ev.details.reason === 'string' && (
                      <p className="text-slate-600">Reason: {ev.details.reason}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function VolunteerAssignmentsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-10 text-center text-xs text-slate-500">
          Loading volunteer assignments...
        </div>
      }
    >
      <VolunteerAssignmentsContent />
    </Suspense>
  );
}
