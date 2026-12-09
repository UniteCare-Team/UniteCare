'use client';

import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  PackageSearch,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type InventoryAssistanceResponse,
  type InventoryRecommendedEntry,
  type NeedCategory,
  type NeedResourceRequirement,
  type NeedUrgency,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

export interface InventoryAssistancePanelProps {
  needId?: string | null;
  submissionId?: string | null;
  branchId?: string | null;
  category: NeedCategory;
  urgency: NeedUrgency;
  operationalSummary: string;
  affectedPeopleCount?: number | null;
  affectedFamiliesCount?: number | null;
  aiAssistEnabled: boolean;
  disabled?: boolean;
  persistedStale?: boolean;
  persistedStaleReason?: string | null;
  onAddResource: (item: NeedResourceRequirement) => void;
}

const STATE_BADGE_STYLES: Record<string, string> = {
  recommended_for_human_review: 'bg-teal-50 border-teal-200 text-teal-900',
  partial_recommendation: 'bg-amber-50 border-amber-200 text-amber-900',
  incompatibility_warning: 'bg-rose-50 border-rose-200 text-rose-900',
  insufficient_context: 'bg-slate-100 border-slate-300 text-slate-800',
  no_suitable_catalog_items: 'bg-slate-100 border-slate-300 text-slate-800',
  privacy_blocked: 'bg-rose-50 border-rose-200 text-rose-900',
  ai_unavailable: 'bg-slate-100 border-slate-300 text-slate-700',
  stale_context: 'bg-amber-50 border-amber-200 text-amber-900',
  human_reviewed: 'bg-emerald-50 border-emerald-200 text-emerald-900',
};

export function InventoryAssistancePanel({
  needId,
  submissionId,
  branchId,
  category,
  urgency,
  operationalSummary,
  affectedPeopleCount,
  affectedFamiliesCount,
  aiAssistEnabled,
  disabled = false,
  persistedStale = false,
  persistedStaleReason = null,
  onAddResource,
}: InventoryAssistancePanelProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<InventoryAssistanceResponse | null>(null);
  const [addedCodes, setAddedCodes] = useState<Set<string>>(new Set());

  const handleRecommend = async () => {
    if (!aiAssistEnabled || disabled) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.recommendInventory({
        need_id: needId || undefined,
        submission_id: submissionId || undefined,
        branch_id: branchId || undefined,
        category,
        urgency,
        operational_summary: operationalSummary.trim() || undefined,
        affected_people_count: affectedPeopleCount ?? undefined,
        affected_families_count: affectedFamiliesCount ?? undefined,
      });
      setResult(res);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load catalog-grounded inventory suggestions. Select supplies manually.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  const handleConfirmAdd = (entry: InventoryRecommendedEntry) => {
    const qty =
      typeof entry.recommended_quantity === 'number' && entry.recommended_quantity > 0
        ? entry.recommended_quantity
        : 1;
    onAddResource({
      name: entry.label,
      quantity: qty,
      unit: entry.unit || 'units',
    });
    setAddedCodes((prev) => new Set(prev).add(entry.catalog_code));
  };

  const effectiveStale = Boolean(result?.stale || (!result && persistedStale));
  const effectiveStaleReason =
    result?.stale_reason || (!result ? persistedStaleReason : null);

  return (
    <div
      data-testid="inventory-assistance-panel"
      className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2.5 text-xs"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="space-y-0.5">
          <p className="font-bold text-slate-900 flex items-center gap-1.5">
            <PackageSearch className="w-4 h-4 text-teal-700" />
            Catalog-Grounded Supply Assistance
          </p>
          <p className="text-[11px] text-slate-600">
            Suggests verified UniteCare catalog items and kits for officer review. Does not check
            live warehouse stock, reserve supplies, or commit inventory.
          </p>
        </div>

        <button
          type="button"
          data-testid="inventory-assist-recommend-btn"
          disabled={!aiAssistEnabled || disabled || loading}
          onClick={handleRecommend}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 text-white font-semibold text-[11px] shrink-0 disabled:opacity-50"
        >
          {loading ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : result ? (
            <RefreshCw className="w-3.5 h-3.5" />
          ) : (
            <Sparkles className="w-3.5 h-3.5" />
          )}
          <span>
            {loading
              ? 'Checking Catalog...'
              : result
                ? 'Refresh Catalog Suggestions'
                : 'Recommend Catalog Items'}
          </span>
        </button>
      </div>

      {!aiAssistEnabled && (
        <div
          data-testid="inventory-assist-disabled-banner"
          className="p-2.5 rounded-lg bg-white border border-slate-200 text-[11px] text-slate-600"
        >
          AI assistance is currently OFF for your profile or session. Manual supply entry remains
          fully available below.
        </div>
      )}

      {effectiveStale && (
        <div
          data-testid="inventory-assist-stale-banner"
          className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-[11px] flex items-start gap-2"
        >
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" />
          <div>
            <p className="font-semibold">
              Previous catalog suggestions may be stale
              {effectiveStaleReason ? ` (${effectiveStaleReason.replace(/_/g, ' ')})` : ''}.
            </p>
            <p>Refresh catalog suggestions or verify quantities manually before submitting.</p>
          </div>
        </div>
      )}

      {error && (
        <div
          data-testid="inventory-assist-error"
          className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-[11px] flex items-start gap-2"
        >
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div
          data-testid="inventory-assist-result"
          className="p-3 rounded-lg bg-white border border-slate-200 space-y-2.5"
        >
          {/* Provenance & Stock-Boundary Badges */}
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              data-testid="inventory-assist-state-badge"
              className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${
                STATE_BADGE_STYLES[result.assistance_state] ||
                'bg-slate-100 border-slate-300 text-slate-800'
              }`}
            >
              {result.state_label}
            </span>
            {result.catalog_verified && (
              <span
                data-testid="inventory-catalog-verified-badge"
                className="px-2 py-0.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-[10px] font-semibold"
              >
                Catalog Verified ({result.catalog_version})
              </span>
            )}
            <span
              data-testid="inventory-stock-not-checked-badge"
              className="px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-semibold"
            >
              {result.stock_verified
                ? 'Authoritative Stock Snapshot'
                : 'Stock Not Checked (No Live Stock)'}
            </span>
          </div>

          <p className="text-[11px] text-slate-600">{result.stock_verification_note}</p>

          {result.rationale && (
            <p className="text-[11px] text-slate-800">
              <strong>Summary:</strong> {result.rationale}
            </p>
          )}

          {result.missing_context.length > 0 && (
            <div
              data-testid="inventory-assist-missing-context"
              className="p-2 rounded bg-amber-50/70 border border-amber-200 text-[11px] text-amber-900"
            >
              <strong>Missing context:</strong> {result.missing_context.join(', ')}
            </div>
          )}

          {result.incompatible_items.length > 0 && (
            <div
              data-testid="inventory-assist-incompatibilities"
              className="p-2 rounded bg-rose-50 border border-rose-200 text-[11px] text-rose-900 space-y-1"
            >
              <p className="font-semibold">Compatibility &amp; Handling Warnings:</p>
              <ul className="list-disc pl-4 space-y-0.5">
                {result.incompatible_items.map((inc) => (
                  <li key={inc.catalog_code}>
                    <strong>{inc.label || inc.catalog_code}:</strong> {inc.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.warnings.length > 0 && (
            <ul
              data-testid="inventory-assist-warnings"
              className="list-disc pl-4 text-[11px] text-amber-800 space-y-0.5"
            >
              {result.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}

          {result.recommendations.length === 0 ? (
            <div
              data-testid="inventory-assist-empty"
              className="p-2.5 rounded bg-slate-50 border border-slate-200 text-[11px] text-slate-600"
            >
              No catalog item suggestions returned for this state. Enter or select supplies manually.
            </div>
          ) : (
            <ul className="space-y-2">
              {result.recommendations.map((entry) => {
                const isAdded = addedCodes.has(entry.catalog_code);
                return (
                  <li
                    key={entry.catalog_code}
                    data-testid={`inventory-rec-${entry.catalog_code}`}
                    className="p-2.5 rounded-lg border border-slate-200 bg-slate-50/60 flex flex-col sm:flex-row sm:items-start justify-between gap-2"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold text-slate-900">{entry.label}</span>
                        <code className="px-1.5 py-0.5 rounded bg-slate-200/70 text-[10px] text-slate-700">
                          {entry.catalog_code}
                        </code>
                        <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] text-slate-700 capitalize">
                          {entry.kind}
                        </span>
                        {entry.requires_cold_chain && (
                          <span className="px-1.5 py-0.5 rounded bg-sky-50 border border-sky-200 text-sky-900 text-[10px] font-semibold">
                            Cold Chain Required
                          </span>
                        )}
                        {entry.requires_clinical_oversight && (
                          <span className="px-1.5 py-0.5 rounded bg-purple-50 border border-purple-200 text-purple-900 text-[10px] font-semibold">
                            Clinical Oversight
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-700">{entry.reason}</p>
                      <p className="text-[10px] text-slate-500">
                        Suggested quantity:{' '}
                        <strong>
                          {entry.recommended_quantity != null
                            ? `${entry.recommended_quantity} ${entry.unit}`
                            : `Not specified (enter ${entry.unit} manually)`}
                        </strong>{' '}
                        • Confidence: {entry.confidence_level} • Officer confirmation required
                      </p>
                      {entry.kit_components.length > 0 && (
                        <p className="text-[10px] text-slate-600">
                          Kit components:{' '}
                          {entry.kit_components
                            .map(
                              (c) =>
                                `${String(c.label || c.item_code)} (${String(c.quantity_per_kit)} ${String(c.unit)})`
                            )
                            .join(', ')}
                        </p>
                      )}
                    </div>

                    <button
                      type="button"
                      data-testid={`inventory-add-btn-${entry.catalog_code}`}
                      disabled={disabled}
                      onClick={() => handleConfirmAdd(entry)}
                      className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg border border-teal-700 text-teal-800 bg-white hover:bg-teal-50 text-[11px] font-semibold shrink-0 disabled:opacity-50"
                    >
                      {isAdded ? (
                        <>
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700" />
                          <span>Added</span>
                        </>
                      ) : (
                        <>
                          <Plus className="w-3.5 h-3.5" />
                          <span>Add to Supply List</span>
                        </>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
