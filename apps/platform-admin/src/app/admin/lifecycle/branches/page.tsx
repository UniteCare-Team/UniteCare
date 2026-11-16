'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import { GitFork, RefreshCw, ExternalLink } from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card } from '@/components/ui/Card';
import { Badge, lifecycleStateToBadgeVariant } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { adminApiClient } from '@/lib/admin-api';
import type { Branch, BranchListResponse } from '@unitecare/api-client';

export default function LifecycleBranchesPage() {
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const [branches, setBranches] = useState<Branch[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadBranches = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data: BranchListResponse = await adminApiClient.branches.list({ limit: 100 });
      setBranches(data.items ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load branches');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && isPlatformAdmin) {
      loadBranches();
    }
  }, [authLoading, isPlatformAdmin, loadBranches]);

  if (authLoading) {
    return (
      <AdminShell breadcrumbs={[{ label: 'Lifecycle' }, { label: 'Branches' }]}>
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
        { label: 'Branches' },
      ]}
    >
      <div className="space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-slate-900">Branches</h1>
            <p className="text-sm text-slate-500 mt-0.5">
              Lifecycle and closure readiness status for all branches.
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={loadBranches} isLoading={isLoading}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
        </div>

        {error && (
          <Alert variant="error" title="Load error">
            {error}
          </Alert>
        )}

        {!isLoading && branches.length === 0 && !error && (
          <Card className="flex flex-col items-center justify-center py-12 text-center">
            <GitFork className="w-10 h-10 text-slate-300 mb-3" />
            <p className="text-sm font-medium text-slate-600">No branches found</p>
            <p className="text-xs text-slate-400 mt-1">
              Branches will appear here once created by NGO administrators.
            </p>
          </Card>
        )}

        {branches.length > 0 && (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-100 bg-slate-50">
                <tr>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Branch
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider hidden sm:table-cell">
                    Code
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Status
                  </th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-slate-500 uppercase tracking-wider hidden md:table-cell">
                    HQ?
                  </th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {branches.map((branch) => (
                  <tr key={branch.id} className="hover:bg-slate-50/60 transition-colors">
                    <td className="px-4 py-3">
                      <div>
                        <p className="font-medium text-slate-800 text-xs">
                          {branch.name}
                        </p>
                        <p className="text-[11px] text-slate-400 font-mono mt-0.5 truncate max-w-[180px]">
                          {branch.id}
                        </p>
                      </div>
                    </td>
                    <td className="px-4 py-3 hidden sm:table-cell">
                      <code className="text-xs bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded">
                        {branch.branch_code ?? '—'}
                      </code>
                    </td>
                    <td className="px-4 py-3">
                      <Badge
                        variant={lifecycleStateToBadgeVariant(branch.operational_status ?? '')}
                      >
                        {branch.operational_status ?? '—'}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 hidden md:table-cell">
                      <span className="text-xs text-slate-600">
                        {branch.is_headquarters ? '✓ HQ' : '—'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/admin/lifecycle/branches/${branch.id}`}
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
