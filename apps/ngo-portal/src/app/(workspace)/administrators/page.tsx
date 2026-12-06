'use client';

import React, { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import type { AdministratorDTO, Branch } from '@unitecare/api-client';
import {
  UserPlus,
  Search,
  Filter,
  Shield,
  Trash2,
  AlertCircle,
  Building,
  RefreshCw,
  ArrowRight,
  Info,
  Clock,
} from 'lucide-react';
import { InviteAdministratorDialog } from '@/components/InviteAdministratorDialog';

export default function AdministratorsPage() {
  const { organization, dashboard, isLoading: authLoading } = useAuth();
  const { t } = useLanguage();
  const orgId = organization?.id;

  const [administrators, setAdministrators] = useState<AdministratorDTO[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'organization' | 'branch'>('all');
  const [isInviteDialogOpen, setIsInviteDialogOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null
  );
  const [revokingGrantId, setRevokingGrantId] = useState<string | null>(null);

  const pendingMembershipCount =
    dashboard?.operational_summary?.pending_membership_requests_count ?? 0;

  const fetchAdministrators = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    try {
      const [data, branchRes] = await Promise.all([
        apiClient.governance.listAdministrators(
          orgId,
          'active',
          scopeFilter === 'all' ? undefined : scopeFilter
        ),
        apiClient.organizations.getBranches(orgId, { limit: 100 }).catch(() => ({ items: [] })),
      ]);
      // Strictly display only active, approved administrators
      setAdministrators(
        (data || []).filter((admin) => !admin.status || admin.status.toLowerCase() === 'active')
      );
      setBranches(branchRes.items || []);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load administrators directory.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setLoading(false);
    }
  }, [orgId, scopeFilter]);

  useEffect(() => {
    if (orgId) {
      fetchAdministrators();
    }
  }, [orgId, fetchAdministrators]);

  const handleRevoke = async (admin: AdministratorDTO) => {
    if (!orgId) return;
    if (admin.isOwner) {
      setFeedback({
        type: 'error',
        message: 'NGO Owners cannot be directly revoked from this view. Use the Ownership Workspace.',
      });
      return;
    }

    const displayName =
      admin.fullName || admin.full_name || admin.name || admin.email || admin.userId;
    const confirmRevoke = confirm(
      `Are you sure you want to revoke ${admin.roleCode.replace(/_/g, ' ')} permissions for ${displayName}?`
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
        admin.scopeId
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

  const roleLabels: Record<string, string> = {
    ngo_owner: t.role_ngo_owner || 'NGO Owner',
    ngo_hq_admin: t.role_ngo_hq_admin || 'NGO HQ Administrator',
    branch_admin: t.role_branch_admin || 'Branch Administrator',
    department_operations_manager:
      t.role_department_operations_manager || 'Department Operations Manager',
    finance_manager: t.role_finance_manager || 'Finance Manager',
    volunteer: t.role_volunteer || 'Volunteer',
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
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="administrators-page">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {t.admins_title || 'Organization Administrators'}
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            {t.admins_subtitle ||
              'Active, approved administrators with authorized access to this organization.'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setIsInviteDialogOpen(true)}
          className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-medium text-sm shadow-sm transition-colors"
        >
          <UserPlus className="w-4 h-4" />
          <span>{t.admins_invite_btn || 'Invite Administrator'}</span>
        </button>
      </div>

      {/* Clear separation notice: Active Administrators vs Pending Applications */}
      <div
        data-testid="administrators-active-only-notice"
        className="p-4 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs text-slate-700"
      >
        <div className="flex items-start gap-2.5">
          <Info className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
          <p>
            {t.admins_active_only_note ||
              'This directory lists only approved, active administrators. Pending administrator applications are reviewed under Membership Requests.'}
          </p>
        </div>
        <Link
          href="/membership-requests"
          data-testid="administrators-to-membership-requests-link"
          className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg font-semibold whitespace-nowrap shrink-0 transition-colors ${
            pendingMembershipCount > 0
              ? 'bg-amber-100 hover:bg-amber-200 text-amber-950 border border-amber-300'
              : 'bg-white hover:bg-slate-100 text-teal-700 border border-slate-200'
          }`}
        >
          {pendingMembershipCount > 0 && <Clock className="w-3.5 h-3.5 text-amber-700" />}
          <span>
            {pendingMembershipCount > 0
              ? `${pendingMembershipCount} ${t.admins_pending_requests_banner || 'pending membership/administrator application(s) awaiting review.'}`
              : t.admins_go_to_requests || 'Review Membership Requests →'}
          </span>
          {pendingMembershipCount > 0 && <ArrowRight className="w-3.5 h-3.5" />}
        </Link>
      </div>

      {feedback && (
        <div
          role={feedback.type === 'error' ? 'alert' : 'status'}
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
            placeholder={
              t.admins_search_placeholder || 'Search administrators by name, email, or role...'
            }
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
              type="button"
              onClick={() => setScopeFilter('all')}
              className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
                scopeFilter === 'all'
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.all || 'All'}
            </button>
            <button
              type="button"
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
              type="button"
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
            type="button"
            onClick={fetchAdministrators}
            disabled={loading}
            className="p-2 border border-slate-300 rounded-lg hover:bg-slate-50 text-slate-600 transition-colors"
            title={t.refresh || 'Refresh'}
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

      {/* Active Administrators Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm" data-testid="active-administrators-table">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-200 text-xs font-semibold text-slate-600 uppercase tracking-wider">
                <th className="py-3.5 px-5">{t.nav_administrators || 'Administrator'}</th>
                <th className="py-3.5 px-5">{t.header_role_label || 'Role'}</th>
                <th className="py-3.5 px-5">Scope / Branch</th>
                <th className="py-3.5 px-5">Appointed Date</th>
                <th className="py-3.5 px-5">{t.status || 'Status'}</th>
                <th className="py-3.5 px-5 text-right">{t.actions || 'Actions'}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filteredAdmins.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-slate-500">
                    {t.admins_empty || 'No active administrators match your current filter.'}
                  </td>
                </tr>
              ) : (
                filteredAdmins.map((admin) => {
                  const displayName =
                    admin.fullName || admin.full_name || admin.name || admin.email || 'Unnamed';
                  return (
                    <tr
                      key={admin.grantId}
                      data-testid={`active-admin-row-${admin.userId}`}
                      className="hover:bg-slate-50/60 transition-colors"
                    >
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
                          <span className="font-medium text-slate-800">
                            {roleLabels[admin.roleCode] || admin.roleCode.replace(/_/g, ' ')}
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
                          {t.active || 'Active'}
                        </span>
                      </td>

                      <td className="py-4 px-5 text-right">
                        {admin.isOwner ? (
                          <span className="text-xs font-medium text-slate-400 italic">
                            Protected Owner
                          </span>
                        ) : (
                          <button
                            type="button"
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
