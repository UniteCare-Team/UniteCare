'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import { Building2, RefreshCw, ExternalLink } from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card } from '@/components/ui/Card';
import { Badge, lifecycleStateToBadgeVariant } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { adminApiClient } from '@/lib/admin-api';
import type { Organization, OrganizationListResponse } from '@unitecare/api-client';

export default function LifecycleOrganizationsPage() {
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOrganizations = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data: OrganizationListResponse = await adminApiClient.organizations.list({
        limit: 50,
      });
      setOrganizations(data.items ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load organizations');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && isPlatformAdmin) {
      loadOrganizations();
    }
  }, [authLoading, isPlatformAdmin, loadOrganizations]);

  if (authLoading) {
    return (
      <AdminShell breadcrumbs={[{ label: 'Lifecycle' }, { label: 'Organizations' }]}>
        <div className="flex items-center justify-center h-48 text-slate-400 text-sm">
          Verifying access…
        </div>
      </AdminShell>
    );
  }

  if (accessDenied) {
    return (
      <AdminShell>
        <Alert variant="error" title="Access Denied">
          Your account does not have Platform Administrator privileges.
        </Alert>
      </AdminShell>
    );
  }

  return (
    <AdminShell
      breadcrumbs={[
        { label: 'Lifecycle', href: '/admin/lifecycle/overview' },
        { label: 'Organizations' },
      ]}
    >
      <div className="space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-slate-900">Organizations</h1>
            <p className="text-sm text-slate-500 mt-0.5">
              Lifecycle state for all registered NGO organizations.
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={loadOrganizations} isLoading={isLoading}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
        </div>

        {error && (
          <Alert variant="error" title="Load error">
            {error}
          </Alert>
        )}

        {!isLoading && organizations.length === 0 && !error && (
          <Card className="flex flex-col items-center justify-center py-12 text-center">
            <Building2 className="w-10 h-10 text-slate-300 mb-3" />
            <p className="text-sm font-medium text-slate-600">No organizations found</p>
            <p className="text-xs text-slate-400 mt-1">
              Organizations will appear here once registered.
            </p>
          </Card>
        )}

        {organizations.length > 0 && (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-100 bg-slate-50">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Organization
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider hidden sm:table-cell">
                    Category
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider hidden md:table-cell">
                    Location
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {organizations.map((org) => (
                  <tr key={org.id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="px-4 py-3">
                      <div>
                        <p className="font-medium text-slate-800 text-xs">
                          {org.display_name ?? org.name}
                        </p>
                        <p className="text-[11px] text-slate-400 font-mono mt-0.5 truncate max-w-[180px]">
                          {org.id}
                        </p>
                      </div>
                    </td>
                    <td className="px-4 py-3 hidden sm:table-cell">
                      <span className="text-xs text-slate-600 capitalize">
                        {org.category?.replace(/_/g, ' ') ?? '—'}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <Badge variant={lifecycleStateToBadgeVariant(org.status ?? '')}>
                          {org.status ?? '—'}
                        </Badge>
                        <Badge variant={lifecycleStateToBadgeVariant(org.verification_status ?? '')}>
                          {org.verification_status ?? '—'}
                        </Badge>
                      </div>
                    </td>
                    <td className="px-4 py-3 hidden md:table-cell">
                      <span className="text-xs text-slate-600">
                        {[org.city, org.country_code].filter(Boolean).join(', ') || '—'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/admin/lifecycle/organizations/${org.id}`}
                        className="inline-flex items-center gap-1 text-xs text-violet-600 hover:text-violet-800 font-medium"
                      >
                        View lifecycle
                        <ExternalLink className="w-3 h-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AdminShell>
  );
}
