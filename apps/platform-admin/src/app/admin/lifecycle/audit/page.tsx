'use client';

import React, { useEffect, useState, useCallback } from 'react';
import { RefreshCw, ClipboardList } from 'lucide-react';
import { AdminShell } from '@/components/layout/AdminShell';
import { Card } from '@/components/ui/Card';
import { Badge, lifecycleStateToBadgeVariant } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert } from '@/components/ui/Alert';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { adminApiClient } from '@/lib/admin-api';
import type { LifecycleAuditEvent } from '@unitecare/api-client';

const SAMPLE_ENTITY_ID = '00000000-0000-0000-0000-000000000000';

function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-GB', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export default function LifecycleAuditPage() {
  const { isPlatformAdmin, accessDenied, isLoading: authLoading } = useAdminAuth();
  const [events, setEvents] = useState<LifecycleAuditEvent[]>([]);
  const [entityId, setEntityId] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  const loadHistory = useCallback(async (id: string) => {
    if (!id.trim()) return;
    setIsLoading(true);
    setError(null);
    setSearched(true);
    try {
      const data = await adminApiClient.lifecycle.getLifecycleHistory(id.trim(), 100);
      setEvents(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load lifecycle history');
      setEvents([]);
    } finally {
      setIsLoading(false);
    }
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadHistory(entityId);
  };

  if (authLoading) {
    return (
      <AdminShell breadcrumbs={[{ label: 'Lifecycle' }, { label: 'Audit Log' }]}>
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
        { label: 'Audit Log' },
      ]}
    >
      <div className="space-y-5">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Lifecycle Audit Log</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            View the full state-transition history for any organization or branch entity.
          </p>
        </div>

        {/* Entity search */}
        <Card>
          <form onSubmit={handleSearch} className="flex items-end gap-3">
            <div className="flex-1">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Entity ID (Organization or Branch UUID)
              </label>
              <input
                type="text"
                value={entityId}
                onChange={(e) => setEntityId(e.target.value)}
                placeholder={SAMPLE_ENTITY_ID}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-violet-500"
              />
            </div>
            <Button
              type="submit"
              variant="primary"
              size="md"
              isLoading={isLoading}
              disabled={!entityId.trim()}
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Load History
            </Button>
          </form>
        </Card>

        {error && (
          <Alert variant="error" title="Load error">
            {error}
          </Alert>
        )}

        {searched && !isLoading && events.length === 0 && !error && (
          <Card className="flex flex-col items-center justify-center py-12 text-center">
            <ClipboardList className="w-10 h-10 text-slate-300 mb-3" />
            <p className="text-sm font-medium text-slate-600">No audit events found</p>
            <p className="text-xs text-slate-400 mt-1">
              No lifecycle history exists for this entity ID.
            </p>
          </Card>
        )}

        {events.length > 0 && (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="px-4 py-3 border-b border-slate-100 bg-slate-50 flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-600">
                {events.length} event{events.length !== 1 ? 's' : ''}
              </span>
              <span className="text-xs text-slate-400 font-mono truncate max-w-xs">{entityId}</span>
            </div>
            <div className="divide-y divide-slate-100">
              {events.map((event, idx) => (
                <div key={idx} className="px-4 py-3 flex items-start gap-4 hover:bg-slate-50/60">
                  <div className="flex-shrink-0 mt-0.5">
                    <div className="w-2 h-2 rounded-full bg-violet-400 mt-1" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-semibold text-slate-800">{event.event_name}</span>
                      {event.previous_state && (
                        <>
                          <Badge variant={lifecycleStateToBadgeVariant(event.previous_state)}>
                            {event.previous_state.replace(/_/g, ' ')}
                          </Badge>
                          <span className="text-xs text-slate-400">→</span>
                        </>
                      )}
                      <Badge variant={lifecycleStateToBadgeVariant(event.new_state)}>
                        {event.new_state.replace(/_/g, ' ')}
                      </Badge>
                    </div>
                    {event.reason && (
                      <p className="text-xs text-slate-500 mt-0.5 truncate">{event.reason}</p>
                    )}
                    <div className="flex items-center gap-3 mt-1">
                      <span className="text-[11px] text-slate-400">{formatDate(event.timestamp)}</span>
                      {event.actor_id && (
                        <span className="text-[11px] text-slate-400 font-mono truncate">
                          actor: {event.actor_id}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AdminShell>
  );
}
