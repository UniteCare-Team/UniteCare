'use client';

import React, { useState } from 'react';
import { Activity, RefreshCw, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card, CardHeader, CardTitle } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { adminApiClient } from '@/lib/admin-api';

export default function SchedulerPage() {
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const [isRunning, setIsRunning] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [lastRunTime, setLastRunTime] = useState<Date | null>(null);

  const handleRunScheduler = async () => {
    setIsRunning(true);
    setResult(null);
    try {
      const res = await adminApiClient.lifecycle.triggerScheduler();
      setResult({ ok: true, message: res.message || 'Scheduler run complete.' });
      setLastRunTime(new Date());
    } catch (err) {
      setResult({
        ok: false,
        message: err instanceof Error ? err.message : 'Scheduler run failed.',
      });
    } finally {
      setIsRunning(false);
    }
  };

  if (authLoading) {
    return (
      <AdminShell breadcrumbs={[{ label: 'Lifecycle' }, { label: 'Scheduler' }]}>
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
        { label: 'Scheduler Control' },
      ]}
    >
      <div className="space-y-5 max-w-2xl">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Scheduler Control</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Manually trigger the lifecycle scheduler to process expired standbys, inactivity
            cycles, and outbox messages.
          </p>
        </div>

        <Alert variant="warning" title="Manual trigger">
          The scheduler runs automatically on a configured daily cadence. Use this control only
          for administrative testing, emergency processing, or when the daily run has been
          confirmed to have failed.
        </Alert>

        <Card>
          <CardHeader>
            <CardTitle>
              <span className="flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-slate-400" />
                Lifecycle Scheduler
              </span>
            </CardTitle>
          </CardHeader>

          <div className="space-y-4">
            <div className="text-sm text-slate-600">
              <p className="font-medium text-slate-700 mb-1">The scheduler performs:</p>
              <ul className="list-disc list-inside space-y-1 text-xs text-slate-500">
                <li>Auto-resume expired standby periods</li>
                <li>Advance inactivity reminder milestones</li>
                <li>Send inactivity reminder notifications</li>
                <li>Flush pending outbox messages</li>
              </ul>
            </div>

            {lastRunTime && (
              <div className="flex items-center gap-2 text-xs text-slate-500 bg-slate-50 rounded-lg px-3 py-2">
                <RefreshCw className="w-3.5 h-3.5 text-slate-400" />
                Last manually triggered:{' '}
                <span className="font-medium text-slate-700">
                  {lastRunTime.toLocaleTimeString('en-GB')}
                </span>
              </div>
            )}

            <Button
              variant="primary"
              size="md"
              onClick={handleRunScheduler}
              isLoading={isRunning}
            >
              <Activity className="w-3.5 h-3.5" />
              {isRunning ? 'Running…' : 'Run Scheduler Now'}
            </Button>
          </div>
        </Card>

        {result && (
          <Alert
            variant={result.ok ? 'success' : 'error'}
            title={result.ok ? 'Scheduler completed' : 'Scheduler failed'}
            dismissible
            onDismiss={() => setResult(null)}
          >
            <div className="flex items-start gap-2">
              {result.ok ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-500 flex-shrink-0 mt-0.5" />
              ) : (
                <AlertTriangle className="w-4 h-4 text-rose-500 flex-shrink-0 mt-0.5" />
              )}
              <span>{result.message}</span>
            </div>
          </Alert>
        )}
      </div>
    </AdminShell>
  );
}
