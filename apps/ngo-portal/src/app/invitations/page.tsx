'use client';

import React, { useState, useEffect } from 'react';
import { DEMO_CONTEXT, apiClient } from '@/lib/api';
import type { InvitationDTO, InvitationStatus } from '@unitecare/api-client';
import {
  Mail,
  RotateCw,
  Ban,
  Info,
  Clock,
  CheckCircle2,
  AlertCircle,
  X,
  Building,
  UserPlus,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { InviteAdministratorDialog } from '@/components/InviteAdministratorDialog';

// Simulated initial invitations for college demo
const initialMockInvitations: InvitationDTO[] = [
  {
    id: 'inv-101',
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: DEMO_CONTEXT.branches[0].id,
    recipientEmail: 'priya.sharma@unitecare.org',
    intendedRole: 'branch_admin',
    scopeType: 'branch',
    scopeId: DEMO_CONTEXT.branches[0].id,
    status: 'pending',
    expiresAt: new Date(Date.now() + 6 * 24 * 3600 * 1000).toISOString(),
    createdAt: new Date().toISOString(),
    invitedByUserId: DEMO_CONTEXT.currentUser.id,
    personalMessage: 'Please accept invitation to manage Kolkata Branch.',
    acceptedAt: null,
    acceptedByUserId: null,
    revokedAt: null,
    revokedByUserId: null,
  },
  {
    id: 'inv-102',
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: null,
    recipientEmail: 'rahul.verma@unitecare.org',
    intendedRole: 'department_operations_manager',
    scopeType: 'organization',
    scopeId: DEMO_CONTEXT.currentOrgId,
    status: 'pending',
    expiresAt: new Date(Date.now() + 5 * 24 * 3600 * 1000).toISOString(),
    createdAt: new Date(Date.now() - 24 * 3600 * 1000).toISOString(),
    invitedByUserId: DEMO_CONTEXT.currentUser.id,
    personalMessage: 'Leading community operations.',
    acceptedAt: null,
    acceptedByUserId: null,
    revokedAt: null,
    revokedByUserId: null,
  },
  {
    id: 'inv-103',
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: DEMO_CONTEXT.branches[1].id,
    recipientEmail: 'ananya.sen@unitecare.org',
    intendedRole: 'branch_admin',
    scopeType: 'branch',
    scopeId: DEMO_CONTEXT.branches[1].id,
    status: 'accepted',
    expiresAt: new Date(Date.now() - 2 * 24 * 3600 * 1000).toISOString(),
    createdAt: new Date(Date.now() - 5 * 24 * 3600 * 1000).toISOString(),
    invitedByUserId: DEMO_CONTEXT.currentUser.id,
    personalMessage: null,
    acceptedAt: new Date(Date.now() - 3 * 24 * 3600 * 1000).toISOString(),
    acceptedByUserId: '77777777-7777-7777-7777-777777777777',
    revokedAt: null,
    revokedByUserId: null,
  },
  {
    id: 'inv-104',
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: null,
    recipientEmail: 'old.consultant@ngo.org',
    intendedRole: 'finance_manager',
    scopeType: 'organization',
    scopeId: DEMO_CONTEXT.currentOrgId,
    status: 'revoked',
    expiresAt: new Date(Date.now() - 10 * 24 * 3600 * 1000).toISOString(),
    createdAt: new Date(Date.now() - 12 * 24 * 3600 * 1000).toISOString(),
    invitedByUserId: DEMO_CONTEXT.currentUser.id,
    personalMessage: null,
    acceptedAt: null,
    acceptedByUserId: null,
    revokedAt: new Date(Date.now() - 11 * 24 * 3600 * 1000).toISOString(),
    revokedByUserId: DEMO_CONTEXT.currentUser.id,
  },
];

export default function InvitationsPage() {
  const [invitations, setInvitations] = useState<InvitationDTO[]>(initialMockInvitations);
  const [activeTab, setActiveTab] = useState<'all' | InvitationStatus>('all');
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const [selectedInvitation, setSelectedInvitation] = useState<InvitationDTO | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null,
  );
  const [actionLoadingId, setActionLoadingId] = useState<string | null>(null);

  const fetchInvitations = async () => {
    try {
      const data = await apiClient.governance.listInvitations(
        DEMO_CONTEXT.currentOrgId,
        activeTab === 'all' ? undefined : activeTab,
      );
      if (data && data.length > 0) {
        setInvitations(data);
      }
    } catch {
      // In development/mock mode, retain simulated invitations
    }
  };

  useEffect(() => {
    fetchInvitations();
  }, [activeTab]);

  const handleResend = async (invitation: InvitationDTO) => {
    setActionLoadingId(invitation.id);
    setFeedback(null);
    try {
      const res = await apiClient.governance.resendInvitation(
        DEMO_CONTEXT.currentOrgId,
        invitation.id,
      );
      setFeedback({
        type: 'success',
        message: `Invitation resent to ${invitation.recipientEmail}. Cryptographic token was rotated and delivery was ${
          res.delivery_successful ? 'successful' : 'queued'
        }.`,
      });
      fetchInvitations();
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : 'Failed to resend invitation.';
      setFeedback({ type: 'error', message: errorMsg });
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleRevoke = async (invitation: InvitationDTO) => {
    const reason = prompt('Please enter a reason for revoking this invitation (optional):');
    if (reason === null) return;

    setActionLoadingId(invitation.id);
    setFeedback(null);
    try {
      await apiClient.governance.revokeInvitation(
        DEMO_CONTEXT.currentOrgId,
        invitation.id,
        { reason: reason || undefined },
      );
      setFeedback({
        type: 'success',
        message: `Invitation to ${invitation.recipientEmail} has been securely revoked.`,
      });
      setInvitations((prev) =>
        prev.map((i) =>
          i.id === invitation.id
            ? { ...i, status: 'revoked' as InvitationStatus, revokedAt: new Date().toISOString() }
            : i,
        ),
      );
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : 'Failed to revoke invitation.';
      setFeedback({ type: 'error', message: errorMsg });
    } finally {
      setActionLoadingId(null);
    }
  };

  const filteredInvitations = invitations.filter((inv) => {
    if (activeTab === 'all') return true;
    return inv.status === activeTab;
  });

  const getStatusBadge = (status: InvitationStatus) => {
    switch (status) {
      case 'pending':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200 flex items-center space-x-1 w-fit">
            <Clock className="w-3 h-3" />
            <span>Pending</span>
          </span>
        );
      case 'accepted':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center space-x-1 w-fit">
            <CheckCircle2 className="w-3 h-3" />
            <span>Accepted</span>
          </span>
        );
      case 'expired':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-300 w-fit">
            Expired
          </span>
        );
      case 'revoked':
        return (
          <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200 w-fit">
            Revoked
          </span>
        );
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: 'Invitations' }]}>
      <div className="space-y-6 max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Administrator Invitations</h1>
          <p className="text-sm text-slate-500 mt-1">
            Track, resend, and revoke secure single-use administrator invitations.
          </p>
        </div>
        <button
          onClick={() => setIsInviteOpen(true)}
          className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-medium text-sm shadow-sm transition-colors"
        >
          <UserPlus className="w-4 h-4" />
          <span>New Invitation</span>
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

      {/* Status Tabs */}
      <div className="flex border-b border-slate-200 space-x-6 text-sm font-medium">
        {(['all', 'pending', 'accepted', 'expired', 'revoked'] as const).map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={`pb-3 capitalize transition-colors relative ${
              activeTab === tab
                ? 'text-teal-600 font-bold border-b-2 border-teal-600'
                : 'text-slate-500 hover:text-slate-900'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Invitations Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase tracking-wider">
                <th className="py-3.5 px-5">Recipient</th>
                <th className="py-3.5 px-5">Intended Role</th>
                <th className="py-3.5 px-5">Scope</th>
                <th className="py-3.5 px-5">Sent Date</th>
                <th className="py-3.5 px-5">Expires Date</th>
                <th className="py-3.5 px-5">Status</th>
                <th className="py-3.5 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filteredInvitations.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-500">
                    No invitations found in this status category.
                  </td>
                </tr>
              ) : (
                filteredInvitations.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="py-4 px-5">
                      <div className="flex items-center space-x-2.5">
                        <Mail className="w-4 h-4 text-slate-400" />
                        <span className="font-semibold text-slate-900">{inv.recipientEmail}</span>
                      </div>
                    </td>

                    <td className="py-4 px-5 font-medium text-slate-800 capitalize">
                      {inv.intendedRole.replace(/_/g, ' ')}
                    </td>

                    <td className="py-4 px-5">
                      <div className="flex items-center space-x-1.5 text-xs text-slate-600">
                        <Building className="w-3.5 h-3.5 text-slate-400" />
                        <span>
                          {inv.scopeType === 'organization'
                            ? 'Headquarters'
                            : DEMO_CONTEXT.branches.find((b) => b.id === inv.branchId)?.name ||
                              'Branch Scoped'}
                        </span>
                      </div>
                    </td>

                    <td className="py-4 px-5 text-xs text-slate-500">
                      {new Date(inv.createdAt).toLocaleDateString()}
                    </td>

                    <td className="py-4 px-5 text-xs text-slate-500">
                      {new Date(inv.expiresAt).toLocaleDateString()}
                    </td>

                    <td className="py-4 px-5">{getStatusBadge(inv.status)}</td>

                    <td className="py-4 px-5 text-right">
                      <div className="flex items-center justify-end space-x-2">
                        <button
                          onClick={() => setSelectedInvitation(inv)}
                          className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors"
                          title="View Details"
                        >
                          <Info className="w-4 h-4" />
                        </button>

                        {inv.status === 'pending' && (
                          <>
                            <button
                              onClick={() => handleResend(inv)}
                              disabled={actionLoadingId === inv.id}
                              className="p-1.5 rounded-lg text-teal-600 hover:text-teal-800 hover:bg-teal-50 transition-colors"
                              title="Resend Invitation (Rotate Token)"
                            >
                              <RotateCw
                                className={`w-4 h-4 ${
                                  actionLoadingId === inv.id ? 'animate-spin' : ''
                                }`}
                              />
                            </button>

                            <button
                              onClick={() => handleRevoke(inv)}
                              disabled={actionLoadingId === inv.id}
                              className="p-1.5 rounded-lg text-rose-600 hover:text-rose-800 hover:bg-rose-50 transition-colors"
                              title="Revoke Invitation"
                            >
                              <Ban className="w-4 h-4" />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Details Modal */}
      {selectedInvitation && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 backdrop-blur-sm p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden border border-slate-200">
            <div className="px-6 py-4 bg-navy-900 text-white flex items-center justify-between">
              <h3 className="text-base font-semibold">Invitation Audit Details</h3>
              <button
                onClick={() => setSelectedInvitation(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 space-y-3 text-sm">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Invitation ID
                </p>
                <p className="font-mono text-xs text-slate-800 mt-0.5">{selectedInvitation.id}</p>
              </div>

              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Recipient Email
                </p>
                <p className="font-medium text-slate-900 mt-0.5">
                  {selectedInvitation.recipientEmail}
                </p>
              </div>

              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Intended Role & Scope
                </p>
                <p className="text-slate-800 mt-0.5 capitalize">
                  {selectedInvitation.intendedRole.replace(/_/g, ' ')} (
                  {selectedInvitation.scopeType})
                </p>
              </div>

              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Security Hash
                </p>
                <p className="text-xs text-slate-600 mt-0.5">
                  Stored as SHA-256 digest in database. Raw token protected against exposure.
                </p>
              </div>

              {selectedInvitation.personalMessage && (
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Personal Message
                  </p>
                  <p className="text-xs text-slate-700 bg-slate-50 p-2.5 rounded-lg border border-slate-200 mt-0.5 italic">
                    &quot;{selectedInvitation.personalMessage}&quot;
                  </p>
                </div>
              )}

              <div className="pt-3 border-t border-slate-100 flex justify-end">
                <button
                  onClick={() => setSelectedInvitation(null)}
                  className="px-4 py-2 text-sm font-medium text-white bg-navy-900 hover:bg-navy-800 rounded-lg transition-colors"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Invite Dialog */}
      <InviteAdministratorDialog
        isOpen={isInviteOpen}
        onClose={() => setIsInviteOpen(false)}
        onSuccess={() => {
          fetchInvitations();
        }}
      />
    </div>
  </AppShell>
  );
}

