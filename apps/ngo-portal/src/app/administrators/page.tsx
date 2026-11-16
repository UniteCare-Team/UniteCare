'use client';

import React, { useState, useEffect } from 'react';
import { DEMO_CONTEXT, apiClient } from '@/lib/api';
import type { AdministratorDTO } from '@unitecare/api-client';
import {
  Users,
  UserPlus,
  Search,
  Filter,
  Shield,
  Trash2,
  AlertCircle,
  Building,
  RefreshCw,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { InviteAdministratorDialog } from '@/components/InviteAdministratorDialog';

// Simulated initial administrator directory records for the college demonstration
const initialMockAdministrators: AdministratorDTO[] = [
  {
    grantId: '1001-grant',
    userId: DEMO_CONTEXT.currentUser.id,
    name: 'Akash Mondal',
    email: 'akash.mondal@unitecare.org',
    roleCode: 'ngo_owner',
    scopeType: 'organization',
    scopeId: DEMO_CONTEXT.currentOrgId,
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: null,
    grantedAt: '2026-10-15T09:00:00Z',
    grantedByUserId: null,
    isOwner: true,
  },
  {
    grantId: '1002-grant',
    userId: '44444444-4444-4444-8444-444444444444',
    name: 'Krishnendu Chatterjee',
    email: 'krishnendu@unitecare.org',
    roleCode: 'ngo_hq_admin',
    scopeType: 'organization',
    scopeId: DEMO_CONTEXT.currentOrgId,
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: null,
    grantedAt: '2026-10-18T14:30:00Z',
    grantedByUserId: DEMO_CONTEXT.currentUser.id,
    isOwner: false,
  },
  {
    grantId: '1003-grant',
    userId: '55555555-5555-4555-8555-555555555555',
    name: 'Subhrangsu Das',
    email: 'subhrangsu@unitecare.org',
    roleCode: 'branch_admin',
    scopeType: 'branch',
    scopeId: DEMO_CONTEXT.branches[0].id,
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: DEMO_CONTEXT.branches[0].id,
    grantedAt: '2026-10-20T11:15:00Z',
    grantedByUserId: DEMO_CONTEXT.currentUser.id,
    isOwner: false,
  },
  {
    grantId: '1004-grant',
    userId: '66666666-6666-4666-8666-666666666666',
    name: 'Sougata Paul',
    email: 'sougata@unitecare.org',
    roleCode: 'finance_manager',
    scopeType: 'organization',
    scopeId: DEMO_CONTEXT.currentOrgId,
    organizationId: DEMO_CONTEXT.currentOrgId,
    branchId: null,
    grantedAt: '2026-10-22T16:00:00Z',
    grantedByUserId: DEMO_CONTEXT.currentUser.id,
    isOwner: false,
  },
];

export default function AdministratorsPage() {
  const [administrators, setAdministrators] = useState<AdministratorDTO[]>(
    initialMockAdministrators,
  );
  const [searchQuery, setSearchQuery] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'organization' | 'branch'>('all');
  const [isInviteDialogOpen, setIsInviteDialogOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null,
  );
  const [revokingGrantId, setRevokingGrantId] = useState<string | null>(null);

  const fetchAdministrators = async () => {
    setLoading(true);
    try {
      const data = await apiClient.governance.listAdministrators(
        DEMO_CONTEXT.currentOrgId,
        'active',
        scopeFilter === 'all' ? undefined : scopeFilter,
      );
      if (data && data.length > 0) {
        setAdministrators(data);
      }
    } catch {
      // In development/mock mode, retain simulated administrators if backend is unreachable
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAdministrators();
  }, [scopeFilter]);

  const handleRevoke = async (admin: AdministratorDTO) => {
    if (admin.isOwner) {
      alert('NGO Owners cannot be directly revoked from this view. Use the Ownership Workspace.');
      return;
    }

    const confirmRevoke = confirm(
      `Are you sure you want to revoke ${admin.roleCode.replace(/_/g, ' ')} permissions for ${
        admin.email || admin.name || admin.userId
      }?`,
    );
    if (!confirmRevoke) return;

    setRevokingGrantId(admin.grantId);
    setFeedback(null);

    try {
      await apiClient.governance.revokeAdministrator(
        DEMO_CONTEXT.currentOrgId,
        admin.userId,
        admin.roleCode,
        admin.scopeType,
        admin.scopeId,
      );
      setFeedback({
        type: 'success',
        message: `Successfully revoked role permissions for ${admin.email || admin.name}.`,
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
    const matchesSearch =
      (admin.name?.toLowerCase() || '').includes(searchQuery.toLowerCase()) ||
      (admin.email?.toLowerCase() || '').includes(searchQuery.toLowerCase()) ||
      admin.roleCode.toLowerCase().includes(searchQuery.toLowerCase());

    const matchesScope =
      scopeFilter === 'all' || admin.scopeType.toLowerCase() === scopeFilter;

    return matchesSearch && matchesScope;
  });

  return (
    <AppShell breadcrumbs={[{ label: 'Administrators' }]}>
      <div className="space-y-6 max-w-7xl mx-auto">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Administrators Directory</h1>
          <p className="text-sm text-slate-500 mt-1">
            Manage authorized administrators, scope boundaries, and role assignments.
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
                filteredAdmins.map((admin) => (
                  <tr key={admin.grantId} className="hover:bg-slate-50/60 transition-colors">
                    <td className="py-4 px-5">
                      <div className="flex items-center space-x-3">
                        <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 text-slate-700 flex items-center justify-center font-bold text-xs">
                          {(admin.name || admin.email || 'U').substring(0, 2).toUpperCase()}
                        </div>
                        <div>
                          <p className="font-semibold text-slate-900">{admin.name || 'Unnamed'}</p>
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
                            : DEMO_CONTEXT.branches.find((b) => b.id === admin.branchId)?.name ||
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
                ))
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
  </AppShell>
  );
}

