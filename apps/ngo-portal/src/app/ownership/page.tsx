'use client';

import React, { useState } from 'react';
import { DEMO_CONTEXT, apiClient } from '@/lib/api';
import type {
  OrganizationOwnerDTO,
  OwnershipTransferDTO,
  ApprovalDecision,
} from '@unitecare/api-client';
import {
  ShieldAlert,
  UserCheck,
  UserMinus,
  UserPlus,
  ArrowRightLeft,
  CheckCircle2,
  Clock,
  AlertTriangle,
  AlertCircle,
  X,
  FileCheck,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';

const initialOwners: OrganizationOwnerDTO[] = [
  {
    id: 'owner-1',
    organizationId: DEMO_CONTEXT.currentOrgId,
    userId: DEMO_CONTEXT.currentUser.id,
    status: 'active',
    isPrimaryRepresentative: true,
    appointedByUserId: null,
    appointedAt: '2026-09-01T00:00:00Z',
    removedAt: null,
  },
  {
    id: 'owner-2',
    organizationId: DEMO_CONTEXT.currentOrgId,
    userId: '88888888-8888-4888-8888-888888888888',
    status: 'active',
    isPrimaryRepresentative: false,
    appointedByUserId: DEMO_CONTEXT.currentUser.id,
    appointedAt: '2026-10-10T12:00:00Z',
    removedAt: null,
  },
];

const initialTransfers: OwnershipTransferDTO[] = [
  {
    id: 'transfer-901',
    organizationId: DEMO_CONTEXT.currentOrgId,
    currentOwnerUserId: DEMO_CONTEXT.currentUser.id,
    proposedOwnerUserId: '88888888-8888-4888-8888-888888888888',
    status: 'organization_approval_pending',
    reason: 'Planned governance succession and executive board rotation.',
    approvalMode: 'single',
    governancePolicyVersion: 1,
    initiatedAt: new Date(Date.now() - 48 * 3600 * 1000).toISOString(),
    completedAt: null,
    approvals: [],
  },
];

export default function OwnershipPage() {
  const [owners, setOwners] = useState<OrganizationOwnerDTO[]>(initialOwners);
  const [transfers, setTransfers] = useState<OwnershipTransferDTO[]>(initialTransfers);
  const [isAppointOpen, setIsAppointOpen] = useState(false);
  const [isTransferOpen, setIsTransferOpen] = useState(false);
  const [newOwnerUserId, setNewOwnerUserId] = useState('');
  const [newOwnerIsPrimary, setNewOwnerIsPrimary] = useState(false);
  const [transferProposedUserId, setTransferProposedUserId] = useState('');
  const [transferReason, setTransferReason] = useState('');
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null,
  );
  const [actionLoading, setActionLoading] = useState(false);

  const activeOwners = owners.filter((o) => o.status === 'active');

  const handleAppointOwner = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newOwnerUserId) return;
    setActionLoading(true);
    setFeedback(null);

    try {
      const appointed = await apiClient.governance.appointOwner(DEMO_CONTEXT.currentOrgId, {
        user_id: newOwnerUserId.trim(),
        is_primary_representative: newOwnerIsPrimary,
      });

      setOwners((prev) => [
        ...prev.map((o) => (newOwnerIsPrimary ? { ...o, isPrimaryRepresentative: false } : o)),
        appointed,
      ]);
      setFeedback({
        type: 'success',
        message: `Successfully appointed new co-owner (${appointed.userId}).`,
      });
      setIsAppointOpen(false);
      setNewOwnerUserId('');
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to appoint owner.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setActionLoading(false);
    }
  };

  const handleRemoveOwner = async (owner: OrganizationOwnerDTO) => {
    if (activeOwners.length <= 1) {
      alert('Sole Owner Protection: Cannot remove the only remaining active owner.');
      return;
    }

    const reason = prompt(
      `Please provide a recorded governance reason for removing owner ${owner.userId}:`,
    );
    if (!reason) return;

    setActionLoading(true);
    setFeedback(null);

    try {
      await apiClient.governance.removeOwner(DEMO_CONTEXT.currentOrgId, {
        user_id: owner.userId,
        reason,
      });

      setOwners((prev) =>
        prev.map((o) =>
          o.id === owner.id ? { ...o, status: 'removed', removedAt: new Date().toISOString() } : o,
        ),
      );
      setFeedback({
        type: 'success',
        message: `Owner ${owner.userId} successfully removed from organization governance.`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to remove owner.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setActionLoading(false);
    }
  };

  const handleSetPrimary = async (owner: OrganizationOwnerDTO) => {
    setActionLoading(true);
    setFeedback(null);

    try {
      await apiClient.governance.setPrimaryRepresentative(DEMO_CONTEXT.currentOrgId, {
        user_id: owner.userId,
      });

      setOwners((prev) =>
        prev.map((o) => ({
          ...o,
          isPrimaryRepresentative: o.id === owner.id,
        })),
      );
      setFeedback({
        type: 'success',
        message: `Primary representative successfully updated to ${owner.userId}.`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to update primary representative.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setActionLoading(false);
    }
  };

  const handleInitiateTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transferProposedUserId || !transferReason) return;
    setActionLoading(true);
    setFeedback(null);

    try {
      const transfer = await apiClient.governance.initiateTransfer(DEMO_CONTEXT.currentOrgId, {
        proposed_owner_user_id: transferProposedUserId.trim(),
        reason: transferReason.trim(),
      });

      setTransfers((prev) => [transfer, ...prev]);
      setFeedback({
        type: 'success',
        message:
          'Ownership transfer request initiated successfully. Awaiting required organization and platform reviews.',
      });
      setIsTransferOpen(false);
      setTransferProposedUserId('');
      setTransferReason('');
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to initiate transfer.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setActionLoading(false);
    }
  };

  const handleReviewTransfer = async (
    transfer: OwnershipTransferDTO,
    decision: ApprovalDecision,
  ) => {
    const reason = prompt(
      `Enter reason for ${decision === 'approved' ? 'approving' : 'rejecting'} this transfer:`,
    );
    if (reason === null) return;

    setActionLoading(true);
    setFeedback(null);

    try {
      const updated = await apiClient.governance.reviewTransfer(
        DEMO_CONTEXT.currentOrgId,
        transfer.id,
        {
          decision,
          decision_reason: reason || undefined,
        },
      );

      setTransfers((prev) => prev.map((t) => (t.id === transfer.id ? updated : t)));
      setFeedback({
        type: 'success',
        message: `Transfer decision recorded as ${decision.toUpperCase()}. Next stage: ${updated.status}.`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to record decision.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: 'Ownership & Transfers' }]}>
      <div className="space-y-8 max-w-7xl mx-auto">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Organization Ownership Workspace</h1>
          <p className="text-sm text-slate-500 mt-1">
            Manage multi-owner appointments, primary representatives, and controlled ownership
            transfers.
          </p>
        </div>
        <div className="flex items-center space-x-3">
          <button
            onClick={() => setIsAppointOpen(true)}
            className="inline-flex items-center space-x-2 px-4 py-2 rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 font-medium text-sm transition-colors"
          >
            <UserPlus className="w-4 h-4 text-teal-600" />
            <span>Appoint Co-Owner</span>
          </button>
          <button
            onClick={() => setIsTransferOpen(true)}
            className="inline-flex items-center space-x-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-medium text-sm shadow-sm transition-colors"
          >
            <ArrowRightLeft className="w-4 h-4" />
            <span>Initiate Transfer</span>
          </button>
        </div>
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

      {/* Current Owners Section */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900">Active Organization Owners</h2>
            <p className="text-xs text-slate-500">
              Multiple concurrent owners are supported without imposing single-owner limitations.
            </p>
          </div>
          <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-teal-50 text-teal-700 border border-teal-200">
            {activeOwners.length} Active {activeOwners.length === 1 ? 'Owner' : 'Co-Owners'}
          </span>
        </div>

        <div className="divide-y divide-slate-200">
          {owners.map((owner) => (
            <div
              key={owner.id}
              className="p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 hover:bg-slate-50/50 transition-colors"
            >
              <div className="flex items-center space-x-3">
                <div className="w-10 h-10 rounded-full bg-teal-100 text-teal-700 flex items-center justify-center font-bold text-sm">
                  {owner.userId === DEMO_CONTEXT.currentUser.id
                    ? 'AM'
                    : owner.userId.substring(0, 2).toUpperCase()}
                </div>
                <div>
                  <div className="flex items-center space-x-2">
                    <span className="font-semibold text-slate-900">
                      {owner.userId === DEMO_CONTEXT.currentUser.id
                        ? `${DEMO_CONTEXT.currentUser.name} (You)`
                        : `Owner ${owner.userId.substring(0, 8)}...`}
                    </span>
                    {owner.isPrimaryRepresentative && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 border border-amber-300 flex items-center space-x-1">
                        <UserCheck className="w-3 h-3 text-amber-700" />
                        <span>Primary Representative</span>
                      </span>
                    )}
                    {owner.status === 'removed' && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-500 border border-slate-300">
                        Removed
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Appointed: {new Date(owner.appointedAt).toLocaleDateString()}
                  </p>
                </div>
              </div>

              {owner.status === 'active' && (
                <div className="flex items-center space-x-3">
                  {!owner.isPrimaryRepresentative && (
                    <button
                      onClick={() => handleSetPrimary(owner)}
                      disabled={actionLoading}
                      className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-100 transition-colors"
                    >
                      Designate Primary
                    </button>
                  )}
                  {activeOwners.length > 1 && (
                    <button
                      onClick={() => handleRemoveOwner(owner)}
                      disabled={actionLoading}
                      className="p-1.5 rounded-lg text-rose-600 hover:bg-rose-50 transition-colors"
                      title="Remove Owner"
                    >
                      <UserMinus className="w-4 h-4" />
                    </button>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Ownership Transfer Tracker */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h2 className="text-base font-bold text-slate-900">Ownership Transfer Workflow</h2>
          <p className="text-xs text-slate-500">
            Lifecycle: DRAFT → SUBMITTED → ORG_APPROVAL_PENDING → PLATFORM_APPROVAL_PENDING → APPROVED
            → COMPLETED
          </p>
        </div>

        <div className="p-6 space-y-6">
          {transfers.length === 0 ? (
            <p className="text-sm text-slate-500 text-center py-4">
              No active or historical ownership transfers.
            </p>
          ) : (
            transfers.map((transfer) => (
              <div
                key={transfer.id}
                className="p-5 rounded-xl border border-slate-200 bg-slate-50/50 space-y-4"
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                      Transfer ID: {transfer.id}
                    </span>
                    <h3 className="text-sm font-bold text-slate-900 mt-0.5">
                      Transfer to Proposed Owner: {transfer.proposedOwnerUserId.substring(0, 18)}...
                    </h3>
                  </div>
                  <span className="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-amber-50 text-amber-800 border border-amber-200">
                    {transfer.status.replace(/_/g, ' ')}
                  </span>
                </div>

                <p className="text-xs text-slate-600 italic bg-white p-3 rounded-lg border border-slate-200">
                  Reason: &quot;{transfer.reason}&quot;
                </p>

                {/* Visual Progress Steps */}
                <div className="grid grid-cols-4 gap-2 pt-2 text-center text-xs">
                  <div className="p-2 rounded-lg bg-teal-50 border border-teal-200 text-teal-800 font-semibold">
                    1. Initiated
                  </div>
                  <div
                    className={`p-2 rounded-lg font-semibold ${
                      transfer.status === 'organization_approval_pending'
                        ? 'bg-amber-100 border border-amber-300 text-amber-900 animate-pulse'
                        : 'bg-teal-50 border border-teal-200 text-teal-800'
                    }`}
                  >
                    2. Org Approval
                  </div>
                  <div
                    className={`p-2 rounded-lg font-semibold ${
                      transfer.status === 'platform_approval_pending'
                        ? 'bg-amber-100 border border-amber-300 text-amber-900 animate-pulse'
                        : transfer.status === 'approved' || transfer.status === 'completed'
                          ? 'bg-teal-50 border border-teal-200 text-teal-800'
                          : 'bg-slate-100 text-slate-400'
                    }`}
                  >
                    3. Platform Admin Review
                  </div>
                  <div
                    className={`p-2 rounded-lg font-semibold ${
                      transfer.status === 'completed'
                        ? 'bg-emerald-100 border border-emerald-300 text-emerald-900'
                        : 'bg-slate-100 text-slate-400'
                    }`}
                  >
                    4. Completed
                  </div>
                </div>

                {/* Actions for Organization Review */}
                {transfer.status === 'organization_approval_pending' && (
                  <div className="pt-3 border-t border-slate-200 flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-600">
                      As authorized owner, submit your governance decision:
                    </span>
                    <div className="flex space-x-2">
                      <button
                        onClick={() => handleReviewTransfer(transfer, 'rejected')}
                        disabled={actionLoading}
                        className="px-3 py-1.5 rounded-lg border border-rose-300 text-rose-700 hover:bg-rose-50 text-xs font-semibold transition-colors"
                      >
                        Reject Transfer
                      </button>
                      <button
                        onClick={() => handleReviewTransfer(transfer, 'approved')}
                        disabled={actionLoading}
                        className="px-3 py-1.5 rounded-lg bg-teal-600 text-white hover:bg-teal-700 text-xs font-semibold shadow-sm transition-colors"
                      >
                        Approve Organization Transfer
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Appoint Co-Owner Modal */}
      {isAppointOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 backdrop-blur-sm p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden border border-slate-200">
            <div className="px-6 py-4 bg-navy-900 text-white flex items-center justify-between">
              <h3 className="text-base font-semibold">Appoint Co-Owner</h3>
              <button onClick={() => setIsAppointOpen(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleAppointOwner} className="p-6 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  User ID (Canonical WP5 User Account) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. 88888888-8888-4888-8888-888888888888"
                  value={newOwnerUserId}
                  onChange={(e) => setNewOwnerUserId(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="flex items-center space-x-2">
                <input
                  type="checkbox"
                  id="primaryRep"
                  checked={newOwnerIsPrimary}
                  onChange={(e) => setNewOwnerIsPrimary(e.target.checked)}
                  className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                />
                <label htmlFor="primaryRep" className="text-xs font-medium text-slate-700">
                  Designate as Primary Representative
                </label>
              </div>

              <div className="pt-3 border-t border-slate-100 flex justify-end space-x-3">
                <button
                  type="button"
                  onClick={() => setIsAppointOpen(false)}
                  className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="px-4 py-2 text-sm font-medium text-white bg-teal-600 hover:bg-teal-700 rounded-lg shadow-sm"
                >
                  Confirm Appointment
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Initiate Transfer Modal */}
      {isTransferOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 backdrop-blur-sm p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden border border-slate-200">
            <div className="px-6 py-4 bg-navy-900 text-white flex items-center justify-between">
              <h3 className="text-base font-semibold">Initiate Ownership Transfer</h3>
              <button onClick={() => setIsTransferOpen(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleInitiateTransfer} className="p-6 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Proposed New Owner (User ID) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. 99999999-9999-4999-8999-999999999999"
                  value={transferProposedUserId}
                  onChange={(e) => setTransferProposedUserId(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Formal Reason for Transfer *
                </label>
                <textarea
                  rows={3}
                  required
                  placeholder="Provide detailed governance justification for board records..."
                  value={transferReason}
                  onChange={(e) => setTransferReason(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
              </div>

              <div className="text-xs text-slate-500 space-y-1 bg-amber-50 p-3 rounded-lg border border-amber-200 text-amber-900">
                <p className="font-semibold">Mandatory Security Workflow:</p>
                <p>• Current ownership remains active during review.</p>
                <p>• Mandatory Platform Administrator approval is enforced before transfer completes.</p>
              </div>

              <div className="pt-3 border-t border-slate-100 flex justify-end space-x-3">
                <button
                  type="button"
                  onClick={() => setIsTransferOpen(false)}
                  className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="px-4 py-2 text-sm font-medium text-white bg-teal-600 hover:bg-teal-700 rounded-lg shadow-sm"
                >
                  Submit Transfer Request
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  </AppShell>
  );
}

