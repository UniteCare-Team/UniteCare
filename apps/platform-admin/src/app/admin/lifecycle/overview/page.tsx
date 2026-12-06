'use client';

import React, { useEffect, useState, useCallback } from 'react';
import {
  Building2,
  GitFork,
  Clock,
  AlertTriangle,
  RefreshCw,
  CheckCircle2,
  Activity,
} from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card, CardHeader, CardTitle } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { adminApiClient } from '@/lib/admin-api';
import type { PlatformAdminOverview } from '@unitecare/api-client';

interface StatCardProps {
  label: string;
  value: number;
  icon: React.ReactNode;
  variant?: 'default' | 'warning' | 'danger' | 'success';
}

function StatCard({ label, value, icon, variant = 'default' }: StatCardProps) {
  const colors = {
    default: 'text-slate-700',
    warning: 'text-amber-600',
    danger: 'text-rose-600',
    success: 'text-emerald-600',
  };

  return (
    <Card className="flex items-start gap-4">
      <div className="p-2.5 rounded-xl bg-slate-100 text-slate-500 flex-shrink-0">{icon}</div>
      <div className="min-w-0">
        <p className="text-xs text-slate-500 mb-0.5">{label}</p>
        <p className={`text-2xl font-bold ${colors[variant]}`}>{value}</p>
      </div>
    </Card>
  );
}

export default function LifecycleOverviewPage() {
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const { t } = useLanguage();
  const [overview, setOverview] = useState<PlatformAdminOverview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [schedulerRunning, setSchedulerRunning] = useState(false);
  const [schedulerResult, setSchedulerResult] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await adminApiClient.lifecycle.getAdminOverview();
      setOverview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load lifecycle overview');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && isPlatformAdmin) {
      loadOverview();
    }
  }, [authLoading, isPlatformAdmin, loadOverview]);

  const handleRunScheduler = async () => {
    setSchedulerRunning(true);
    setSchedulerResult(null);
    try {
      const result = await adminApiClient.lifecycle.triggerScheduler();
      setSchedulerResult(result.message || 'Scheduler run complete.');
      await loadOverview();
    } catch (err) {
      setSchedulerResult(err instanceof Error ? err.message : 'Scheduler run failed.');
    } finally {
      setSchedulerRunning(false);
    }
  };

  if (authLoading) {
    return (
      <AdminShell breadcrumbs={[{ label: 'Lifecycle' }, { label: 'Overview' }]}>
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
          Your account does not have Platform Administrator privileges. Contact a super-admin to
          request access.
        </Alert>
      </AdminShell>
    );
  }

  return (
    <AdminShell breadcrumbs={[{ label: 'Lifecycle' }, { label: 'Overview' }]}>
      <div className="space-y-6">
        {/* Page heading */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-slate-900">{t.admin_lifecycle_title}</h1>
            <p className="text-sm text-slate-500 mt-0.5">
              {t.admin_lifecycle_subtitle}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={loadOverview}
              isLoading={isLoading}
              title={t.refresh}
            >
              <RefreshCw className="w-3.5 h-3.5" />
              {t.refresh}
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={handleRunScheduler}
              isLoading={schedulerRunning}
            >
              <Activity className="w-3.5 h-3.5" />
              {t.admin_lifecycle_run_scheduler}
            </Button>
          </div>
        </div>

        {/* Scheduler result */}
        {schedulerResult && (
          <Alert
            variant={schedulerResult.toLowerCase().includes('fail') ? 'error' : 'success'}
            dismissible
            onDismiss={() => setSchedulerResult(null)}
          >
            {schedulerResult}
          </Alert>
        )}

        {/* Error state */}
        {error && (
          <Alert variant="error" title="Failed to load overview">
            {error}
          </Alert>
        )}

        {/* Stat grid — Organizations */}
        <div>
          <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
            Organizations
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <StatCard
              label="Active"
              value={overview?.total_active_organizations ?? 0}
              icon={<CheckCircle2 className="w-5 h-5" />}
              variant="success"
            />
            <StatCard
              label="Standby"
              value={overview?.total_standby_organizations ?? 0}
              icon={<Clock className="w-5 h-5" />}
              variant="warning"
            />
            <StatCard
              label="Inactive"
              value={overview?.total_inactive_organizations ?? 0}
              icon={<Building2 className="w-5 h-5" />}
            />
            <StatCard
              label="Suspended"
              value={overview?.total_suspended_organizations ?? 0}
              icon={<AlertTriangle className="w-5 h-5" />}
              variant="danger"
            />
          </div>
        </div>

        {/* Stat grid — Branches */}
        <div>
          <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
            Branches
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            <StatCard
              label="Total Branches"
              value={overview?.total_branches ?? 0}
              icon={<GitFork className="w-5 h-5" />}
              variant="success"
            />
            <StatCard
              label="On Standby"
              value={overview?.total_standby_branches ?? 0}
              icon={<Clock className="w-5 h-5" />}
              variant="warning"
            />
            <StatCard
              label="Closure Pending"
              value={overview?.total_closure_pending_branches ?? 0}
              icon={<AlertTriangle className="w-5 h-5" />}
              variant="danger"
            />
          </div>
        </div>

        {/* Action queues */}
        <div>
          <h2 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
            Action Queues
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Card className="flex items-center justify-between gap-4">
              <div>
                <p className="text-xs text-slate-500">Pending Reactivations</p>
                <p className="text-xl font-bold text-slate-800 mt-0.5">
                  {overview?.pending_reactivations_count ?? 0}
                </p>
              </div>
              <Badge
                variant={
                  (overview?.pending_reactivations_count ?? 0) > 0 ? 'standby' : 'active'
                }
              >
                {(overview?.pending_reactivations_count ?? 0) > 0 ? 'Needs review' : 'Clear'}
              </Badge>
            </Card>
            <Card className="flex items-center justify-between gap-4">
              <div>
                <p className="text-xs text-slate-500">Upcoming Warnings</p>
                <p className="text-xl font-bold text-slate-800 mt-0.5">
                  {overview?.upcoming_warnings_count ?? 0}
                </p>
              </div>
              <Badge
                variant={
                  (overview?.upcoming_warnings_count ?? 0) > 0 ? 'standby' : 'active'
                }
              >
                {(overview?.upcoming_warnings_count ?? 0) > 0 ? 'Attention' : 'Clear'}
              </Badge>
            </Card>
          </div>
        </div>
      </div>
    </AdminShell>
  );
}
