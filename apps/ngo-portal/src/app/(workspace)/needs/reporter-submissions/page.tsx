'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  CheckCircle2,
  ClipboardCheck,
  HeartHandshake,
  Inbox,
  RefreshCw,
  X,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedPoolItem,
} from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import { ReporterReviewPanel } from '@/components/needs/ReporterReviewPanel';

export default function ReporterSubmissionsPage() {
  const router = useRouter();
  const { refreshDashboard } = useAuth();
  const { t } = useLanguage();

  const [items, setItems] = useState<NeedPoolItem[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const loadReporterQueue = useCallback(async () => {
    if (typeof apiClient.needs.listReporterSubmissions !== 'function') {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needs.listReporterSubmissions({ limit: 50 });
      setItems(res.items || []);
      setPendingCount(res.pending_verification_count ?? 0);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load Independent Reporter submissions right now.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadReporterQueue();
  }, [loadReporterQueue]);

  const handleRefreshAll = useCallback(async () => {
    await loadReporterQueue();
    if (refreshDashboard) {
      await refreshDashboard();
    }
  }, [loadReporterQueue, refreshDashboard]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="reporter-submissions-page">
      {/* Header */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <Inbox className="w-5 h-5 text-teal-600" />
            <h1 className="text-2xl font-bold text-slate-900">
              Independent Reporter Submissions
            </h1>
            {!loading && !error && pendingCount > 0 && (
              <span
                data-testid="reporter-pending-count-badge"
                className="px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 text-xs font-bold"
              >
                {pendingCount} pending verification
              </span>
            )}
          </div>
          <p className="text-sm text-slate-500">
            Review field reports submitted by Independent Field Reporters and Independent Social
            Workers. Verify legitimacy first, then accept exclusive operational responsibility or
            release to the Verified Needs Pool.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => void handleRefreshAll()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
          <Link
            href="/needs/pool"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm"
          >
            <HeartHandshake className="w-3.5 h-3.5 text-teal-600" />
            <span>Verified Needs Pool</span>
          </Link>
          <Link
            href="/needs/active"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm"
          >
            <ClipboardCheck className="w-3.5 h-3.5 text-teal-600" />
            <span>{t.nav_active_needs || 'My Active Needs'}</span>
          </Link>
        </div>
      </div>

      {actionSuccess && (
        <div
          role="status"
          data-testid="reporter-submissions-success-banner"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 flex items-center justify-between gap-3 text-xs text-emerald-900"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span className="font-medium">{actionSuccess}</span>
          </div>
          <button
            type="button"
            onClick={() => setActionSuccess(null)}
            aria-label="Dismiss notification"
            className="text-emerald-700 hover:text-emerald-900"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      <ReporterReviewPanel
        items={items}
        loading={loading}
        error={error}
        onRefresh={handleRefreshAll}
        onActionSuccess={(msg) => setActionSuccess(msg)}
        onAcceptedNavigate={(needId) => {
          router.push(`/needs/${needId}`);
        }}
      />
    </div>
  );
}
