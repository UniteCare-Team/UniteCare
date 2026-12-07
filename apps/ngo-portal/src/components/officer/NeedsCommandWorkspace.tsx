'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { Inbox, Loader2, ShieldCheck, Stethoscope, Utensils } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type FieldSubmissionDetail,
  type FieldSubmissionListItem,
  type OfficerOverviewCounts,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  NeedsTriageQueuePane,
  type TriageQueueFilters,
} from './NeedsTriageQueuePane';
import { NeedInvestigationWorkspace } from './NeedInvestigationWorkspace';
import { WorkOrderPane } from './WorkOrderPane';
import type { InvestigationTabKey } from './WorkflowStepper';

const QUEUE_PAGE_SIZE = 15;

export interface NeedsCommandWorkspaceProps {
  counts?: OfficerOverviewCounts | null;
  onFiltersApplyOverviewCounts?: () => void;
}

export function NeedsCommandWorkspace({
  counts,
  onFiltersApplyOverviewCounts,
}: NeedsCommandWorkspaceProps) {
  const { selectedBranchId, refreshCounts } = useOfficerWorkspace();

  const [filters, setFilters] = useState<TriageQueueFilters>({
    search: '',
    category: '',
    urgency: '',
    status: '',
    verification_state: '',
    duplicate_review_state: '',
    sort_by: 'triage_priority',
  });
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [page, setPage] = useState(0);

  const [items, setItems] = useState<FieldSubmissionListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [queueLoading, setQueueLoading] = useState(true);
  const [queueError, setQueueError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<FieldSubmissionDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<InvestigationTabKey>('overview');
  const [mobilePane, setMobilePane] = useState<'queue' | 'investigation' | 'work_order'>('queue');

  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedSearch(filters.search.trim());
      setPage(0);
    }, 250);
    return () => clearTimeout(t);
  }, [filters.search]);

  const loadQueue = useCallback(async () => {
    setQueueLoading(true);
    setQueueError(null);
    try {
      const res = await apiClient.needsOfficer.listSubmissions({
        status: filters.status || undefined,
        urgency: filters.urgency || undefined,
        category: filters.category || undefined,
        verification_state: filters.verification_state || undefined,
        duplicate_review_state: filters.duplicate_review_state || undefined,
        sort_by: filters.sort_by,
        branch_id: selectedBranchId || undefined,
        search: debouncedSearch || undefined,
        skip: page * QUEUE_PAGE_SIZE,
        limit: QUEUE_PAGE_SIZE,
      });
      setItems(res.items);
      setTotal(res.total);
      setSelectedId((prev) => {
        if (prev && res.items.some((it) => it.id === prev)) return prev;
        return res.items[0]?.id || null;
      });
    } catch (err) {
      setQueueError(getSafeUserErrorMessage(err, 'Unable to load Needs Triage Queue.'));
    } finally {
      setQueueLoading(false);
    }
  }, [
    filters.status,
    filters.urgency,
    filters.category,
    filters.verification_state,
    filters.duplicate_review_state,
    filters.sort_by,
    selectedBranchId,
    debouncedSearch,
    page,
  ]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const loadSelectedDetail = useCallback(async (id: string) => {
    setDetailLoading(true);
    setDetailError(null);
    try {
      const detail = await apiClient.needsOfficer.getSubmission(id);
      setSelectedDetail(detail);
    } catch (err) {
      setDetailError(getSafeUserErrorMessage(err, 'Unable to load selected field submission.'));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setSelectedDetail(null);
      return;
    }
    loadSelectedDetail(selectedId);
  }, [selectedId, loadSelectedDetail]);

  const updateFilters = (patch: Partial<TriageQueueFilters>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
    setPage(0);
  };

  const resetFilters = () => {
    setFilters({
      search: '',
      category: '',
      urgency: '',
      status: '',
      verification_state: '',
      duplicate_review_state: '',
      sort_by: 'triage_priority',
    });
    setPage(0);
  };

  const handleDetailUpdated = async (updated: FieldSubmissionDetail) => {
    setSelectedDetail(updated);
    await Promise.all([
      loadQueue(),
      refreshCounts(),
      onFiltersApplyOverviewCounts ? onFiltersApplyOverviewCounts() : Promise.resolve(),
    ]);
  };

  const handleSelectItem = (id: string) => {
    setSelectedId(id);
    setMobilePane('investigation');
  };

  return (
    <section data-testid="needs-command-workspace" className="space-y-3">
      {/* Persistent Operational Domain & Readiness Filter Strip */}
      {counts && (
        <div
          data-testid="workspace-domain-strip"
          className="bg-white border border-slate-200 rounded-xl px-3.5 py-2.5 flex flex-wrap items-center gap-2 text-xs shadow-xs"
        >
          <span className="text-[11px] font-bold text-slate-600 uppercase tracking-wide mr-1">
            Quick Queue Filters:
          </span>
          <button
            type="button"
            onClick={resetFilters}
            data-testid="quick-filter-open"
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-[11px] font-semibold text-slate-800"
          >
            <Inbox className="w-3.5 h-3.5 text-teal-600" />
            <span>Open Queue ({counts.total_open_queue ?? counts.new_submissions_awaiting_review})</span>
          </button>
          <button
            type="button"
            onClick={() => updateFilters({ category: 'food_and_nutrition' })}
            data-testid="quick-filter-food"
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
              filters.category === 'food_and_nutrition'
                ? 'bg-amber-600 text-white border-amber-600'
                : 'bg-amber-50/60 border-amber-200 text-amber-900 hover:bg-amber-100'
            }`}
          >
            <Utensils className="w-3.5 h-3.5" />
            <span>Food &amp; Nutrition ({counts.food_nutrition_count ?? 0})</span>
          </button>
          <button
            type="button"
            onClick={() => updateFilters({ category: 'healthcare' })}
            data-testid="quick-filter-medical"
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-semibold ${
              filters.category === 'healthcare'
                ? 'bg-rose-600 text-white border-rose-600'
                : 'bg-rose-50/60 border-rose-200 text-rose-900 hover:bg-rose-100'
            }`}
          >
            <Stethoscope className="w-3.5 h-3.5" />
            <span>Healthcare &amp; Medical ({counts.healthcare_medical_count ?? 0})</span>
          </button>
          <button
            type="button"
            onClick={() => updateFilters({ duplicate_review_state: 'pending_review' })}
            data-testid="quick-filter-dup-pending"
            className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-[11px] font-semibold text-slate-700"
          >
            Duplicate Pending ({counts.duplicate_review_pending_count ?? 0})
          </button>
          <button
            type="button"
            onClick={() => updateFilters({ verification_state: 'verified' })}
            data-testid="quick-filter-wo-ready"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-[11px] font-semibold text-emerald-900"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Work Order Ready ({counts.work_order_ready_count ?? 0})</span>
          </button>
        </div>
      )}

      {/* Tablet / Mobile Segmented Pane Bar (preserves selected item across breakpoints) */}
      <div className="xl:hidden flex items-center gap-1.5 bg-white p-1.5 rounded-xl border border-slate-200">
        {[
          { key: 'queue', label: `1. Queue (${total})` },
          { key: 'investigation', label: '2. Investigation' },
          { key: 'work_order', label: '3. Work Order' },
        ].map((pane) => (
          <button
            key={pane.key}
            type="button"
            onClick={() => setMobilePane(pane.key as 'queue' | 'investigation' | 'work_order')}
            className={`flex-1 py-1.5 px-2 rounded-lg text-[11px] font-bold transition-colors ${
              mobilePane === pane.key
                ? 'bg-teal-600 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {pane.label}
          </button>
        ))}
      </div>

      {/* Responsive Three-Pane Command Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <div
          className={`xl:col-span-4 ${
            mobilePane === 'queue' ? 'block' : 'hidden xl:block'
          }`}
        >
          <NeedsTriageQueuePane
            items={items}
            total={total}
            page={page}
            pageSize={QUEUE_PAGE_SIZE}
            loading={queueLoading}
            error={queueError}
            selectedId={selectedId}
            filters={filters}
            onFiltersChange={updateFilters}
            onResetFilters={resetFilters}
            onPageChange={setPage}
            onSelect={handleSelectItem}
            onRetry={loadQueue}
          />
        </div>

        <div
          className={`xl:col-span-5 ${
            mobilePane === 'investigation' ? 'block' : 'hidden xl:block'
          }`}
        >
          {detailLoading ? (
            <div className="bg-white rounded-xl border border-slate-200 p-10 flex flex-col items-center justify-center text-slate-500">
              <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
              <span className="text-xs">Loading case investigation...</span>
            </div>
          ) : detailError ? (
            <div className="bg-white rounded-xl border border-rose-200 p-5 text-xs text-rose-800">
              {detailError}
            </div>
          ) : selectedDetail ? (
            <NeedInvestigationWorkspace
              submission={selectedDetail}
              activeTab={activeTab}
              onTabChange={setActiveTab}
              onUpdated={handleDetailUpdated}
            />
          ) : (
            <div
              data-testid="workspace-no-selection"
              className="bg-white rounded-xl border border-slate-200 p-10 text-center space-y-2"
            >
              <p className="text-sm font-semibold text-slate-800">
                Select a Field Report from the Queue
              </p>
              <p className="text-xs text-slate-500">
                Inspect private evidence, check duplicates, complete Food &amp; Medical
                verification, and prepare the NGO Work Order.
              </p>
            </div>
          )}
        </div>

        <div
          className={`xl:col-span-3 ${
            mobilePane === 'work_order' ? 'block' : 'hidden xl:block'
          }`}
        >
          {selectedDetail ? (
            <WorkOrderPane
              submission={selectedDetail}
              onUpdated={handleDetailUpdated}
              onJumpToTab={(tab) => {
                setActiveTab(tab);
                setMobilePane('investigation');
              }}
            />
          ) : (
            <div className="bg-white rounded-xl border border-slate-200 p-6 text-center text-xs text-slate-500">
              Final NGO Work Order unlocks once a report is selected and verified.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
