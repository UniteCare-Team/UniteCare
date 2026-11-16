'use client';

import React, { useEffect, useState, useCallback } from 'react';
import { use } from 'react';
import { RefreshCw, Clock, CheckCircle2, XCircle, AlertTriangle } from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card, CardHeader, CardTitle } from '@/components/ui/Card';
import { Badge, lifecycleStateToBadgeVariant } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { Modal } from '@/components/ui/Modal';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { adminApiClient } from '@/lib/admin-api';
import type {
  EntityLifecycleStanding,
  ClosureReadinessReport,
  Branch,
} from '@unitecare/api-client';

interface PageProps {
  params: Promise<{ branchId: string }>;
}

function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-GB', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZoneName: 'short',
  });
}

export default function BranchLifecyclePage({ params }: PageProps) {
  const { branchId } = use(params);
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const [branch, setBranch] = useState<Branch | null>(null);
  const [lifecycle, setLifecycle] = useState<EntityLifecycleStanding | null>(null);
  const [closureReport, setClosureReport] = useState<ClosureReadinessReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [closureModalOpen, setClosureModalOpen] = useState(false);
  const [closureReason, setClosureReason] = useState('');
  const [closureLoading, setClosureLoading] = useState(false);
  const [actionResult, setActionResult] = useState<{ ok: boolean; message: string } | null>(null);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [branchData, lcData] = await Promise.all([
        adminApiClient.branches.get(branchId),
        adminApiClient.lifecycle.getBranchLifecycle(branchId),
      ]);
      setBranch(branchData);
      setLifecycle(lcData);

      // Load closure readiness if applicable
      try {
        const cr = await adminApiClient.lifecycle.getBranchClosureReadiness(branchId);
        setClosureReport(cr);
      } catch {
        setClosureReport(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load branch lifecycle data');
    } finally {
      setIsLoading(false);
    }
  }, [branchId]);

  useEffect(() => {
    if (!authLoading && isPlatformAdmin) {
      loadData();
    }
  }, [authLoading, isPlatformAdmin, loadData]);

  const handleRequestClosure = async () => {
    setClosureLoading(true);
    try {
      await adminApiClient.lifecycle.requestBranchClosure(branchId, { reason: closureReason });
      setClosureModalOpen(false);
      setActionResult({ ok: true, message: 'Closure request submitted successfully.' });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to request closure',
      });
    } finally {
      setClosureLoading(false);
    }
  };

  const handleCompleteClosure = async () => {
    try {
      await adminApiClient.lifecycle.completeBranchClosure(branchId);
      setActionResult({ ok: true, message: 'Branch closure completed.' });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to complete closure',
      });
    }
  };

  const handleCancelClosure = async () => {
    try {
      await adminApiClient.lifecycle.cancelBranchClosure(branchId);
      setActionResult({ ok: true, message: 'Branch closure cancelled.' });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to cancel closure',
      });
    }
  };

  if (authLoading) {
    return (
      <AdminShell>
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
        { label: 'Branches', href: '/admin/lifecycle/branches' },
        { label: branch?.name ?? branchId },
      ]}
    >
      <div className="space-y-6">
        {/* Page heading */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <h1 className="text-lg font-bold text-slate-900">
                {branch?.name ?? branchId}
              </h1>
              {lifecycle && (
                <Badge variant={lifecycleStateToBadgeVariant(lifecycle.current_state)}>
                  {lifecycle.current_state.replace(/_/g, ' ')}
                </Badge>
              )}
              {branch?.is_headquarters && (
                <Badge variant="primary">HQ</Badge>
              )}
            </div>
            <p className="text-xs text-slate-400 font-mono">{branchId}</p>
          </div>
          <Button variant="ghost" size="sm" onClick={loadData} isLoading={isLoading}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
        </div>

        {actionResult && (
          <Alert
            variant={actionResult.ok ? 'success' : 'error'}
            dismissible
            onDismiss={() => setActionResult(null)}
          >
            {actionResult.message}
          </Alert>
        )}
        {error && (
          <Alert variant="error" title="Load error">
            {error}
          </Alert>
        )}

        {lifecycle && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {/* Lifecycle Status */}
            <Card>
              <CardHeader>
                <CardTitle>Lifecycle State</CardTitle>
              </CardHeader>
              <dl className="space-y-3 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Current State</dt>
                  <dd>
                    <Badge variant={lifecycleStateToBadgeVariant(lifecycle.current_state)}>
                      {lifecycle.current_state.replace(/_/g, ' ')}
                    </Badge>
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Last Activity</dt>
                  <dd className="text-xs text-slate-700">
                    {formatDate(lifecycle.last_meaningful_activity_at)}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Updated</dt>
                  <dd className="text-xs text-slate-700">{formatDate(lifecycle.updated_at)}</dd>
                </div>
              </dl>
            </Card>

            {/* Inactivity Clock */}
            <Card>
              <CardHeader>
                <CardTitle>
                  <span className="flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5 text-slate-400" /> Inactivity Clock
                  </span>
                </CardTitle>
              </CardHeader>
              <dl className="space-y-3 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Elapsed Days</dt>
                  <dd className="font-semibold">
                    {lifecycle.inactivity_summary.effective_elapsed_days}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Days Remaining</dt>
                  <dd className="font-semibold">
                    {lifecycle.inactivity_summary.remaining_days}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Threshold Reached</dt>
                  <dd>
                    {lifecycle.inactivity_summary.is_threshold_reached ? (
                      <span className="flex items-center gap-1 text-rose-600 text-xs font-semibold">
                        <AlertTriangle className="w-3.5 h-3.5" /> Yes
                      </span>
                    ) : (
                      <span className="flex items-center gap-1 text-emerald-600 text-xs font-semibold">
                        <CheckCircle2 className="w-3.5 h-3.5" /> No
                      </span>
                    )}
                  </dd>
                </div>
              </dl>
            </Card>

            {/* Closure Readiness */}
            {closureReport && (
              <Card className="md:col-span-2">
                <CardHeader>
                  <CardTitle>Closure Readiness</CardTitle>
                  <Badge variant={closureReport.is_closure_ready ? 'active' : 'blocked'}>
                    {closureReport.is_closure_ready ? 'Ready' : 'Blocked'}
                  </Badge>
                </CardHeader>
                <div className="space-y-3">
                  {closureReport.checks.map((check) => (
                    <div
                      key={check.check_type}
                      className="flex items-start gap-3 p-3 rounded-lg bg-slate-50 border border-slate-100"
                    >
                      <div className="flex-shrink-0 mt-0.5">
                        {check.status === 'ready' ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                        ) : check.status === 'blocked' ? (
                          <XCircle className="w-4 h-4 text-rose-500" />
                        ) : (
                          <AlertTriangle className="w-4 h-4 text-amber-500" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-semibold text-slate-700 capitalize">
                          {check.check_type}
                        </p>
                        <p className="text-xs text-slate-500 mt-0.5">{check.details}</p>
                        {check.outstanding_count > 0 && (
                          <p className="text-xs text-rose-600 mt-0.5 font-medium">
                            {check.outstanding_count} outstanding
                          </p>
                        )}
                      </div>
                      <Badge variant={lifecycleStateToBadgeVariant(check.status)}>
                        {check.status}
                      </Badge>
                    </div>
                  ))}
                  {closureReport.blocking_reasons.length > 0 && (
                    <Alert variant="error" title="Blocking Reasons">
                      <ul className="list-disc list-inside space-y-0.5">
                        {closureReport.blocking_reasons.map((reason, i) => (
                          <li key={i}>{reason}</li>
                        ))}
                      </ul>
                    </Alert>
                  )}
                </div>
              </Card>
            )}

            {/* Admin Actions */}
            <Card className="md:col-span-2">
              <CardHeader>
                <CardTitle>Admin Actions</CardTitle>
              </CardHeader>
              <div className="flex flex-wrap gap-2">
                {lifecycle.current_state === 'active' && (
                  <Button variant="secondary" size="sm" onClick={() => setClosureModalOpen(true)}>
                    Request Closure
                  </Button>
                )}
                {lifecycle.current_state === 'closure_pending' && (
                  <>
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={handleCompleteClosure}
                      disabled={closureReport !== null && !closureReport.is_closure_ready}
                      title={
                        closureReport && !closureReport.is_closure_ready
                          ? 'Cannot complete: closure checks not passed'
                          : undefined
                      }
                    >
                      Complete Closure
                    </Button>
                    <Button variant="secondary" size="sm" onClick={handleCancelClosure}>
                      Cancel Closure
                    </Button>
                  </>
                )}
                {lifecycle.current_state !== 'active' &&
                  lifecycle.current_state !== 'closure_pending' && (
                    <p className="text-xs text-slate-400">
                      No actions available for state:{' '}
                      <span className="font-medium">{lifecycle.current_state}</span>
                    </p>
                  )}
              </div>
            </Card>
          </div>
        )}
      </div>

      {/* Closure Modal */}
      <Modal
        isOpen={closureModalOpen}
        onClose={() => setClosureModalOpen(false)}
        title="Request Branch Closure"
      >
        <div className="space-y-4">
          <Alert variant="warning" title="Irreversible action">
            Initiating closure will begin the closure review process. All outstanding obligations
            must be resolved before closure can be completed.
          </Alert>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Reason for Closure
            </label>
            <textarea
              rows={3}
              value={closureReason}
              onChange={(e) => setClosureReason(e.target.value)}
              placeholder="Provide a reason for closing this branch…"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500 resize-none"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" size="sm" onClick={() => setClosureModalOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={handleRequestClosure}
              isLoading={closureLoading}
              disabled={!closureReason.trim()}
            >
              Request Closure
            </Button>
          </div>
        </div>
      </Modal>
    </AdminShell>
  );
}
