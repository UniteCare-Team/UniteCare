'use client';

import React, { useEffect, useState, useCallback } from 'react';
import { use } from 'react';
import { RefreshCw, Clock, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card, CardHeader, CardTitle } from '@/components/ui/Card';
import { Badge, lifecycleStateToBadgeVariant } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { Modal } from '@/components/ui/Modal';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { adminApiClient } from '@/lib/admin-api';
import type { EntityLifecycleStanding, Organization } from '@unitecare/api-client';

interface PageProps {
  params: Promise<{ orgId: string }>;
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

export default function OrganizationLifecyclePage({ params }: PageProps) {
  const { orgId } = use(params);
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const [org, setOrg] = useState<Organization | null>(null);
  const [lifecycle, setLifecycle] = useState<EntityLifecycleStanding | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [standbyModalOpen, setStandbyModalOpen] = useState(false);
  const [standbyDays, setStandbyDays] = useState('30');
  const [standbyReason, setStandbyReason] = useState('');
  const [standbyLoading, setStandbyLoading] = useState(false);
  const [actionResult, setActionResult] = useState<{ ok: boolean; message: string } | null>(null);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [orgData, lcData] = await Promise.all([
        adminApiClient.organizations.get(orgId),
        adminApiClient.lifecycle.getOrganizationLifecycle(orgId),
      ]);
      setOrg(orgData);
      setLifecycle(lcData);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load organization lifecycle data');
    } finally {
      setIsLoading(false);
    }
  }, [orgId]);

  useEffect(() => {
    if (!authLoading && isPlatformAdmin) {
      loadData();
    }
  }, [authLoading, isPlatformAdmin, loadData]);

  const handlePlaceStandby = async () => {
    setStandbyLoading(true);
    try {
      await adminApiClient.lifecycle.placeOrganizationStandby(orgId, {
        duration_days: parseInt(standbyDays, 10),
        reason: standbyReason,
      });
      setStandbyModalOpen(false);
      setActionResult({ ok: true, message: 'Organization placed on standby successfully.' });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to place standby',
      });
    } finally {
      setStandbyLoading(false);
    }
  };

  const handleResumeStandby = async () => {
    try {
      await adminApiClient.lifecycle.resumeOrganizationStandby(orgId);
      setActionResult({ ok: true, message: 'Organization standby resumed successfully.' });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to resume standby',
      });
    }
  };

  const handleReviewExtension = async (approved: boolean) => {
    try {
      await adminApiClient.lifecycle.reviewStandbyExtension(orgId, {
        approved,
        review_notes: approved
          ? 'Approved by Platform Administrator'
          : 'Rejected by Platform Administrator',
      });
      setActionResult({
        ok: true,
        message: `Standby extension ${approved ? 'approved' : 'rejected'} successfully.`,
      });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to review standby extension',
      });
    }
  };

  const handleCompleteReverification = async (requestId: string) => {
    try {
      await adminApiClient.lifecycle.completeReverification(requestId);
      setActionResult({
        ok: true,
        message: 'WP6-B reverification completed for reactivation request.',
      });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to complete reverification',
      });
    }
  };

  const handleReviewReactivation = async (requestId: string, approved: boolean) => {
    try {
      await adminApiClient.lifecycle.reviewReactivation(requestId, {
        approved,
        reason: approved
          ? 'WP6-B reverification verified and reactivation approved by Platform Admin'
          : 'Reactivation rejected by Platform Admin',
      });
      setActionResult({
        ok: true,
        message: `Reactivation request ${approved ? 'approved' : 'rejected'} successfully.`,
      });
      await loadData();
    } catch (err) {
      setActionResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Failed to review reactivation',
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

  const inactivitySummary = lifecycle?.inactivity_summary;
  const activeStandby = lifecycle?.active_standby;

  return (
    <AdminShell
      breadcrumbs={[
        { label: 'Lifecycle', href: '/admin/lifecycle/overview' },
        { label: 'Organizations', href: '/admin/lifecycle/organizations' },
        { label: org?.display_name ?? org?.name ?? orgId },
      ]}
    >
      <div className="space-y-6">
        {/* Page heading */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <h1 className="text-lg font-bold text-slate-900">
                {org?.display_name ?? org?.name ?? orgId}
              </h1>
              {lifecycle && (
                <Badge variant={lifecycleStateToBadgeVariant(lifecycle.current_state)}>
                  {lifecycle.current_state.replace(/_/g, ' ')}
                </Badge>
              )}
            </div>
            <p className="text-xs text-slate-400 font-mono">{orgId}</p>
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
                  <dt className="text-slate-500">Updated At</dt>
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
              {inactivitySummary ? (
                <dl className="space-y-3 text-sm">
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Elapsed Days</dt>
                    <dd className="font-semibold text-slate-700">
                      {inactivitySummary.effective_elapsed_days}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Days Remaining</dt>
                    <dd className="font-semibold text-slate-700">
                      {inactivitySummary.remaining_days}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Due Milestone</dt>
                    <dd className="text-slate-700">
                      {inactivitySummary.due_milestone ?? '—'}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-500">Threshold Reached</dt>
                    <dd>
                      {inactivitySummary.is_threshold_reached ? (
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
              ) : (
                <p className="text-xs text-slate-400">No inactivity data available.</p>
              )}
            </Card>

            {/* Active Standby */}
            {activeStandby && (
              <Card className="md:col-span-2">
                <CardHeader>
                  <CardTitle>Active Standby Period</CardTitle>
                  <Badge variant="standby">{activeStandby.status}</Badge>
                </CardHeader>
                <dl className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">Duration Approved</dt>
                    <dd className="font-semibold">{activeStandby.approved_duration_days} days</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">Started</dt>
                    <dd className="text-xs">{formatDate(activeStandby.started_at)}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">Expires</dt>
                    <dd className="text-xs">{formatDate(activeStandby.expires_at)}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">Reason</dt>
                    <dd className="text-xs text-slate-700 truncate">
                      {activeStandby.reason || '—'}
                    </dd>
                  </div>
                </dl>
                {activeStandby.extension_requested_days &&
                  activeStandby.extension_approved == null && (
                    <div className="mt-4 pt-4 border-t border-slate-100 flex items-center justify-between gap-4">
                      <p className="text-xs text-slate-600">
                        Extension requested:{' '}
                        <span className="font-semibold">
                          +{activeStandby.extension_requested_days} days
                        </span>
                      </p>
                      <div className="flex items-center gap-2">
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={() => handleReviewExtension(true)}
                        >
                          Approve Extension
                        </Button>
                        <Button
                          variant="danger"
                          size="sm"
                          onClick={() => handleReviewExtension(false)}
                        >
                          Reject Extension
                        </Button>
                      </div>
                    </div>
                  )}
              </Card>
            )}

            {/* Reactivation & Reverification Review */}
            {lifecycle.latest_reactivation && (
              <Card className="md:col-span-2">
                <CardHeader>
                  <CardTitle>Reactivation & WP6-B Reverification</CardTitle>
                  <Badge variant={lifecycleStateToBadgeVariant(lifecycle.latest_reactivation.status)}>
                    {lifecycle.latest_reactivation.status}
                  </Badge>
                </CardHeader>
                <dl className="grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">Requested At</dt>
                    <dd className="text-xs">
                      {formatDate(lifecycle.latest_reactivation.requested_at)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">WP6-B Reverification</dt>
                    <dd className="text-xs font-semibold">
                      {lifecycle.latest_reactivation.reverification_completed
                        ? 'Completed'
                        : 'Pending Reverification'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500 text-xs mb-0.5">Decision Reason</dt>
                    <dd className="text-xs text-slate-700 truncate">
                      {lifecycle.latest_reactivation.decision_reason || '—'}
                    </dd>
                  </div>
                </dl>
                {lifecycle.latest_reactivation.status === 'pending' && (
                  <div className="mt-4 pt-4 border-t border-slate-100 flex flex-wrap items-center gap-2">
                    {!lifecycle.latest_reactivation.reverification_completed && (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() =>
                          handleCompleteReverification(lifecycle.latest_reactivation!.request_id)
                        }
                      >
                        Complete WP6-B Reverification
                      </Button>
                    )}
                    <Button
                      variant="primary"
                      size="sm"
                      disabled={!lifecycle.latest_reactivation.reverification_completed}
                      onClick={() =>
                        handleReviewReactivation(lifecycle.latest_reactivation!.request_id, true)
                      }
                    >
                      Approve Reactivation
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() =>
                        handleReviewReactivation(lifecycle.latest_reactivation!.request_id, false)
                      }
                    >
                      Reject Reactivation
                    </Button>
                  </div>
                )}
              </Card>
            )}

            {/* Admin Actions */}
            <Card className="md:col-span-2">
              <CardHeader>
                <CardTitle>Admin Actions</CardTitle>
              </CardHeader>
              <div className="flex flex-wrap gap-2">
                {lifecycle.current_state === 'active' && (
                  <Button variant="secondary" size="sm" onClick={() => setStandbyModalOpen(true)}>
                    Place on Standby
                  </Button>
                )}
                {lifecycle.current_state === 'standby' && (
                  <Button variant="primary" size="sm" onClick={handleResumeStandby}>
                    Resume from Standby
                  </Button>
                )}
                {lifecycle.current_state !== 'active' &&
                  lifecycle.current_state !== 'standby' && (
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

      {/* Standby Modal */}
      <Modal
        isOpen={standbyModalOpen}
        onClose={() => setStandbyModalOpen(false)}
        title="Place Organization on Standby"
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Duration (days)
            </label>
            <input
              type="number"
              min={1}
              max={365}
              value={standbyDays}
              onChange={(e) => setStandbyDays(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Reason</label>
            <textarea
              rows={3}
              value={standbyReason}
              onChange={(e) => setStandbyReason(e.target.value)}
              placeholder="Provide a reason for placing the organization on standby…"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-violet-500 resize-none"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="ghost" size="sm" onClick={() => setStandbyModalOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={handlePlaceStandby}
              isLoading={standbyLoading}
              disabled={!standbyReason.trim() || !standbyDays}
            >
              Confirm Standby
            </Button>
          </div>
        </div>
      </Modal>
    </AdminShell>
  );
}
