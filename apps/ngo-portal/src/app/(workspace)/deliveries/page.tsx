'use client';

import React, { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  FileCheck2,
  History,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Truck,
  Upload,
  XCircle,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ActiveNeedItem,
  type AssistanceDeliveryDTO,
  type AssistanceDeliveryDetailDTO,
  type Branch,
  type DeliveryEvidenceKind,
  type DeliveryReportedOutcome,
  type DeliveryStatus,
  type ImpactAISummaryResponse,
  type NeedImpactSummaryResponse,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

const DELIVERY_STATUS_BADGE: Record<DeliveryStatus, { label: string; cls: string }> = {
  draft: {
    label: 'Awaiting Dispatch',
    cls: 'bg-slate-100 text-slate-700 border-slate-300',
  },
  dispatched: {
    label: 'Dispatched (In Transit)',
    cls: 'bg-sky-50 text-sky-800 border-sky-200',
  },
  delivered_awaiting_verification: {
    label: 'Reported — Awaiting Verification',
    cls: 'bg-amber-50 text-amber-900 border-amber-300',
  },
  partially_delivered: {
    label: 'Partially Delivered (Verified)',
    cls: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  },
  verified: {
    label: 'Verified Delivered',
    cls: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  },
  failed: {
    label: 'Failed Delivery',
    cls: 'bg-rose-50 text-rose-800 border-rose-200',
  },
  disputed: {
    label: 'Disputed',
    cls: 'bg-orange-50 text-orange-900 border-orange-300',
  },
  cancelled: {
    label: 'Cancelled',
    cls: 'bg-slate-200 text-slate-700 border-slate-300',
  },
};

function formatDate(val?: string | null): string {
  if (!val) return '—';
  const d = new Date(val);
  return Number.isNaN(d.getTime()) ? val : d.toLocaleString();
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const res = typeof reader.result === 'string' ? reader.result : '';
      const idx = res.indexOf(',');
      resolve(idx >= 0 ? res.slice(idx + 1) : res);
    };
    reader.onerror = () => reject(new Error('Failed to read selected file.'));
    reader.readAsDataURL(file);
  });
}

function DeliveriesContent() {
  const { organization } = useAuth();
  const searchParams = useSearchParams();
  const initialNeedId = searchParams?.get('need_id') || '';
  const initialCollabId = searchParams?.get('collaboration_id') || '';

  const [activeTab, setActiveTab] = useState<'deliveries' | 'impact'>('deliveries');
  const [deliveries, setDeliveries] = useState<AssistanceDeliveryDTO[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [activeNeeds, setActiveNeeds] = useState<ActiveNeedItem[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [impactSummary, setImpactSummary] = useState<NeedImpactSummaryResponse | null>(null);
  const [aiDraftSummary, setAiDraftSummary] = useState<ImpactAISummaryResponse | null>(null);

  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [needFilter, setNeedFilter] = useState<string>(initialNeedId);
  const [branchFilter, setBranchFilter] = useState<string>('');

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  // Create form state
  const [showCreate, setShowCreate] = useState(Boolean(initialNeedId));
  const [createNeedId, setCreateNeedId] = useState(initialNeedId);
  const [createCollabId, setCreateCollabId] = useState(initialCollabId);
  const [createBranchId, setCreateBranchId] = useState('');
  const [createResourceName, setCreateResourceName] = useState('');
  const [createUnit, setCreateUnit] = useState('');
  const [createExpectedQty, setCreateExpectedQty] = useState('');
  const [createDispatchNow, setCreateDispatchNow] = useState(false);
  const [createNotes, setCreateNotes] = useState('');

  // Selected delivery detail & inline workflows
  const [detail, setDetail] = useState<AssistanceDeliveryDetailDTO | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  // Dispatch modal
  const [dispatchTarget, setDispatchTarget] = useState<AssistanceDeliveryDTO | null>(null);
  const [dispatchQty, setDispatchQty] = useState('');
  const [dispatchNotes, setDispatchNotes] = useState('');

  // Report outcome modal
  const [reportTarget, setReportTarget] = useState<AssistanceDeliveryDTO | null>(null);
  const [reportOutcome, setReportOutcome] = useState<DeliveryReportedOutcome>('full');
  const [reportQty, setReportQty] = useState('');
  const [reportNotes, setReportNotes] = useState('');

  // Evidence upload form inside detail drawer
  const [evidenceKind, setEvidenceKind] =
    useState<DeliveryEvidenceKind>('confirmation_document');
  const [evidenceCaption, setEvidenceCaption] = useState('');

  // Verification modal
  const [verifyTarget, setVerifyTarget] = useState<AssistanceDeliveryDTO | null>(null);
  const [verifyDecision, setVerifyDecision] = useState<
    'approve_full' | 'approve_partial' | 'reject' | 'mark_disputed' | 'request_evidence'
  >('approve_full');
  const [verifyQty, setVerifyQty] = useState('');
  const [verifyNotes, setVerifyNotes] = useState('');

  // Reversal modal
  const [reverseTarget, setReverseTarget] = useState<AssistanceDeliveryDTO | null>(null);
  const [reverseStatus, setReverseStatus] = useState<
    'disputed' | 'failed' | 'delivered_awaiting_verification' | 'partially_delivered' | 'verified'
  >('disputed');
  const [reverseCorrectedQty, setReverseCorrectedQty] = useState('');
  const [reverseReason, setReverseReason] = useState('');

  // Cancel modal
  const [cancelTarget, setCancelTarget] = useState<AssistanceDeliveryDTO | null>(null);
  const [cancelReason, setCancelReason] = useState('');

  const eligibleActiveNeeds = useMemo(
    () =>
      activeNeeds.filter(
        (item) =>
          item.collaboration.status === 'accepted' ||
          item.collaboration.status === 'in_progress'
      ),
    [activeNeeds]
  );

  const loadData = useCallback(async () => {
    if (!organization?.id) return;
    setLoading(true);
    setError(null);
    try {
      const [delivRes, activeRes, branchRes, impactRes] = await Promise.all([
        apiClient.deliveries.listOrganizationDeliveries(organization.id, {
          status: statusFilter !== 'all' ? statusFilter : undefined,
          need_id: needFilter || undefined,
          branch_id: branchFilter || undefined,
        }),
        apiClient.needs.listActive({ limit: 100 }).catch(() => null),
        apiClient.branches.list({ organization_id: organization.id, limit: 100 }).catch(() => null),
        apiClient.deliveries
          .getImpactSummary({
            organization_id: organization.id,
            need_id: needFilter || undefined,
            branch_id: branchFilter || undefined,
          })
          .catch(() => null),
      ]);
      setDeliveries(delivRes.items || []);
      setCounts(delivRes.counts_by_status || {});
      if (activeRes) {
        setActiveNeeds(activeRes.items || []);
      }
      if (branchRes?.items) {
        setBranches(branchRes.items);
      }
      if (impactRes) {
        setImpactSummary(impactRes);
      }
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to load assistance deliveries for your organization.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, [organization?.id, statusFilter, needFilter, branchFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Pre-fill resource from matched collaboration
  useEffect(() => {
    if (!createNeedId) return;
    const matched = eligibleActiveNeeds.find((item) => item.need.id === createNeedId);
    if (matched) {
      if (!createCollabId) setCreateCollabId(matched.collaboration.id);
      if (!createBranchId && matched.collaboration.branch_id) {
        setCreateBranchId(matched.collaboration.branch_id);
      }
      const firstRes = matched.collaboration.contributed_resources?.[0];
      if (firstRes && !createResourceName) {
        setCreateResourceName(firstRes.name);
        setCreateUnit(firstRes.unit);
        setCreateExpectedQty(String(firstRes.quantity));
      }
    }
  }, [createNeedId, createCollabId, createBranchId, createResourceName, eligibleActiveNeeds]);

  const openDetail = async (deliveryId: string) => {
    setDetailLoading(true);
    setError(null);
    try {
      const res = await apiClient.deliveries.getDetail(deliveryId);
      setDetail(res);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load delivery history.'));
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!organization?.id || !createNeedId || !createCollabId) return;
    const qty = Number(createExpectedQty);
    if (!Number.isFinite(qty) || qty <= 0) {
      setError('Enter a positive expected delivery quantity.');
      return;
    }
    setBusy(true);
    setError(null);
    setBanner(null);
    try {
      const created = await apiClient.deliveries.createOrganizationDelivery(
        organization.id,
        {
          need_id: createNeedId,
          collaboration_id: createCollabId,
          branch_id: createBranchId || null,
          resource_name: createResourceName.trim(),
          unit: createUnit.trim(),
          expected_quantity: qty,
          dispatch_immediately: createDispatchNow,
          dispatched_quantity: createDispatchNow ? qty : null,
          delivery_notes: createNotes.trim() || null,
        }
      );
      setBanner(
        `Created delivery ${created.delivery_code} (${created.status === 'dispatched' ? 'dispatched' : 'awaiting dispatch'}). Verified impact remains unchanged until human officer verification.`
      );
      setShowCreate(false);
      setCreateResourceName('');
      setCreateUnit('');
      setCreateExpectedQty('');
      setCreateNotes('');
      setDetail(created);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to create delivery record.'));
    } finally {
      setBusy(false);
    }
  };

  const handleDispatchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dispatchTarget) return;
    const qty = Number(dispatchQty);
    if (!Number.isFinite(qty) || qty <= 0) {
      setError('Enter a positive dispatched quantity.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.deliveries.dispatch(dispatchTarget.id, {
        dispatched_quantity: qty,
        dispatch_notes: dispatchNotes.trim() || null,
        expected_version: dispatchTarget.version,
      });
      setBanner(
        `Delivery ${updated.delivery_code} marked Dispatched (${updated.dispatched_quantity} ${updated.unit}). Dispatched items are NOT counted as delivered impact.`
      );
      setDispatchTarget(null);
      setDispatchNotes('');
      if (detail?.id === updated.id) setDetail(updated);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to record dispatch.'));
    } finally {
      setBusy(false);
    }
  };

  const handleReportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reportTarget) return;
    const qty = Number(reportQty);
    if (!Number.isFinite(qty) || qty < 0) {
      setError('Enter a valid non-negative reported quantity.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.deliveries.report(reportTarget.id, {
        outcome: reportOutcome,
        reported_delivered_quantity: qty,
        report_notes: reportNotes.trim() || null,
        expected_version: reportTarget.version,
      });
      setBanner(
        updated.status === 'failed'
          ? `Recorded failed delivery report for ${updated.delivery_code}.`
          : `Reported delivery outcome for ${updated.delivery_code} (${updated.reported_delivered_quantity} ${updated.unit}). Awaiting independent human officer verification.`
      );
      setReportTarget(null);
      setReportNotes('');
      if (detail?.id === updated.id) setDetail(updated);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to submit delivery report.'));
    } finally {
      setBusy(false);
    }
  };

  const handleEvidenceFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !detail) return;
    setBusy(true);
    setError(null);
    try {
      const content_base64 = await fileToBase64(file);
      await apiClient.deliveries.uploadEvidence(detail.id, {
        evidence_kind: evidenceKind,
        file_name: file.name,
        mime_type: file.type || 'application/pdf',
        content_base64,
        caption: evidenceCaption.trim() || null,
      });
      setBanner(`Attached delivery evidence "${file.name}". Evidence must still be reviewed during verification.`);
      setEvidenceCaption('');
      await openDetail(detail.id);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to upload delivery evidence.'));
    } finally {
      setBusy(false);
      e.target.value = '';
    }
  };

  const handleEvidenceReview = async (evidenceId: string, decision: 'accept' | 'reject') => {
    if (!detail) return;
    let reason: string | undefined;
    if (decision === 'reject') {
      const promptRes = window.prompt('Enter rejection reason for this evidence file (min 3 chars):');
      if (!promptRes || promptRes.trim().length < 3) return;
      reason = promptRes.trim();
    }
    setBusy(true);
    setError(null);
    try {
      await apiClient.deliveries.reviewEvidence(detail.id, evidenceId, {
        decision,
        reason,
      });
      setBanner(`Evidence item marked ${decision === 'accept' ? 'accepted' : 'rejected'}.`);
      await openDetail(detail.id);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to review delivery evidence.'));
    } finally {
      setBusy(false);
    }
  };

  const handleVerifySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!verifyTarget) return;
    setBusy(true);
    setError(null);
    try {
      const qtyNum = verifyQty.trim() ? Number(verifyQty) : null;
      const updated = await apiClient.deliveries.verify(verifyTarget.id, {
        decision: verifyDecision,
        verified_quantity:
          verifyDecision === 'approve_full' || verifyDecision === 'approve_partial'
            ? qtyNum
            : null,
        notes: verifyNotes.trim() || null,
        expected_version: verifyTarget.version,
      });
      setBanner(
        `Verification recorded for ${updated.delivery_code} -> ${DELIVERY_STATUS_BADGE[updated.status]?.label || updated.status}.`
      );
      setVerifyTarget(null);
      setVerifyNotes('');
      if (detail?.id === updated.id) setDetail(updated);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to record verification decision.'));
    } finally {
      setBusy(false);
    }
  };

  const handleReverseSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reverseTarget) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.deliveries.reverse(reverseTarget.id, {
        reason: reverseReason.trim(),
        resulting_status: reverseStatus,
        corrected_verified_quantity:
          reverseStatus === 'verified' || reverseStatus === 'partially_delivered'
            ? Number(reverseCorrectedQty)
            : null,
        expected_version: reverseTarget.version,
      });
      setBanner(
        `Recorded auditable verification reversal/correction for ${updated.delivery_code}; impact totals updated.`
      );
      setReverseTarget(null);
      setReverseReason('');
      setReverseCorrectedQty('');
      if (detail?.id === updated.id) setDetail(updated);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to reverse delivery verification.'));
    } finally {
      setBusy(false);
    }
  };

  const handleCancelSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cancelTarget) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await apiClient.deliveries.cancel(cancelTarget.id, {
        reason: cancelReason.trim(),
        expected_version: cancelTarget.version,
      });
      setBanner(`Delivery ${updated.delivery_code} cancelled with audit reason.`);
      setCancelTarget(null);
      setCancelReason('');
      if (detail?.id === updated.id) setDetail(updated);
      await loadData();
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to cancel delivery.'));
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateAISummary = async () => {
    if (!organization?.id) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.deliveries.summarizeImpact({
        organization_id: organization.id,
        need_id: needFilter || null,
        branch_id: branchFilter || null,
      });
      setAiDraftSummary(res);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to summarize verified impact.'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <Truck className="w-6 h-6 text-teal-600" />
            <span>Assistance Deliveries & Verified Impact</span>
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Track dispatch, field reporting, private proof evidence, independent human verification,
            and provenance-backed impact metrics.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTab('deliveries')}
            data-testid="tab-deliveries-btn"
            className={`px-3.5 py-2 rounded-lg text-sm font-semibold border ${
              activeTab === 'deliveries'
                ? 'bg-teal-600 text-white border-teal-600'
                : 'bg-white text-slate-700 border-slate-300'
            }`}
          >
            Delivery Pipeline ({Object.values(counts).reduce((a, b) => a + b, 0)})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('impact')}
            data-testid="tab-impact-btn"
            className={`px-3.5 py-2 rounded-lg text-sm font-semibold border inline-flex items-center gap-1.5 ${
              activeTab === 'impact'
                ? 'bg-emerald-700 text-white border-emerald-700'
                : 'bg-white text-slate-700 border-slate-300'
            }`}
          >
            <BarChart3 className="w-4 h-4" />
            <span>Verified Impact ({impactSummary?.total_verified_deliveries_count ?? 0})</span>
          </button>
          <button
            type="button"
            onClick={() => setShowCreate((v) => !v)}
            data-testid="toggle-create-delivery-btn"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
          >
            <Plus className="w-4 h-4" />
            <span>Plan Delivery</span>
          </button>
          <button
            type="button"
            onClick={() => void loadData()}
            aria-label="Refresh deliveries"
            className="p-2 rounded-lg border border-slate-300 bg-white text-slate-600 hover:text-slate-900"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div
        data-testid="reported-vs-verified-notice"
        className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950 flex items-start gap-2.5"
      >
        <ShieldAlert className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Dispatch and Reported Outcomes are NOT Verified Impact:</span>{' '}
          Volunteer task completions and field delivery reports remain unverified until reviewed and
          approved by an independent authorized officer. Only <span className="font-semibold">Verified Delivered</span>{' '}
          or <span className="font-semibold">Partially Delivered (Verified)</span> quantities feed{' '}
          <code>NeedImpactRecord</code> totals.
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800 flex items-center gap-2"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {banner && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{banner}</span>
        </div>
      )}

      {showCreate && (
        <form
          onSubmit={handleCreate}
          data-testid="create-delivery-form"
          className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">Create Assistance Delivery</h2>
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="text-xs font-semibold text-slate-500 hover:text-slate-800"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Active Need & Contribution
              </label>
              <select
                required
                value={createNeedId}
                onChange={(e) => {
                  const nid = e.target.value;
                  setCreateNeedId(nid);
                  const found = eligibleActiveNeeds.find((i) => i.need.id === nid);
                  setCreateCollabId(found?.collaboration.id || '');
                }}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">Select active need...</option>
                {eligibleActiveNeeds.map((item) => (
                  <option key={item.collaboration.id} value={item.need.id}>
                    {item.need.title} ({item.collaboration.status})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Branch</label>
              <select
                value={createBranchId}
                onChange={(e) => setCreateBranchId(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">Organization HQ / Matching Contribution Branch</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Resource Name
              </label>
              <input
                type="text"
                required
                value={createResourceName}
                onChange={(e) => setCreateResourceName(e.target.value)}
                placeholder="e.g. Clean Water Kits"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Unit</label>
              <input
                type="text"
                required
                value={createUnit}
                onChange={(e) => setCreateUnit(e.target.value)}
                placeholder="e.g. kits"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Expected Quantity
              </label>
              <input
                type="number"
                required
                step="any"
                min="0.01"
                value={createExpectedQty}
                onChange={(e) => setCreateExpectedQty(e.target.value)}
                placeholder="e.g. 50"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={createDispatchNow}
                  onChange={(e) => setCreateDispatchNow(e.target.checked)}
                  className="rounded border-slate-300"
                />
                <span>Dispatch immediately</span>
              </label>
            </div>
          </div>
          <input
            type="text"
            value={createNotes}
            onChange={(e) => setCreateNotes(e.target.value)}
            placeholder="Delivery instructions or staging notes (optional, avoid beneficiary PII)..."
            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
          />
          <button
            type="submit"
            disabled={busy}
            data-testid="submit-create-delivery-btn"
            className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold disabled:opacity-50"
          >
            {busy ? 'Saving...' : 'Create Delivery Record'}
          </button>
        </form>
      )}

      {activeTab === 'deliveries' ? (
        <div className="space-y-4">
          {/* Status filter pills & need/branch filters */}
          <div className="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
            <div className="flex flex-wrap gap-2">
              {(
                [
                  ['all', 'All'],
                  ['draft', 'Awaiting Dispatch'],
                  ['dispatched', 'Dispatched'],
                  ['delivered_awaiting_verification', 'Awaiting Verification'],
                  ['partially_delivered', 'Partially Verified'],
                  ['verified', 'Verified'],
                  ['failed', 'Failed'],
                  ['disputed', 'Disputed'],
                  ['cancelled', 'Cancelled'],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  data-testid={`status-filter-${val}`}
                  onClick={() => setStatusFilter(val)}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold border ${
                    statusFilter === val
                      ? 'bg-slate-900 text-white border-slate-900'
                      : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  {label}
                  {val !== 'all' ? ` (${counts[val] ?? 0})` : ''}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
              <select
                value={needFilter}
                onChange={(e) => setNeedFilter(e.target.value)}
                aria-label="Filter by need"
                className="px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">All Verified Needs</option>
                {activeNeeds.map((i) => (
                  <option key={i.need.id} value={i.need.id}>
                    {i.need.title}
                  </option>
                ))}
              </select>
              <select
                value={branchFilter}
                onChange={(e) => setBranchFilter(e.target.value)}
                aria-label="Filter by branch"
                className="px-3 py-2 rounded-lg border border-slate-300 bg-white"
              >
                <option value="">All Authorized Branches</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Delivery list */}
          {loading ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500 flex items-center justify-center gap-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Loading assistance deliveries...</span>
            </div>
          ) : deliveries.length === 0 ? (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center space-y-2">
              <p className="font-bold text-slate-800">No deliveries match your current filter.</p>
              <p className="text-xs text-slate-500">
                Plan a delivery from an accepted NGO contribution to coordinate dispatch and verification.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {deliveries.map((d) => {
                const badge = DELIVERY_STATUS_BADGE[d.status];
                return (
                  <div
                    key={d.id}
                    data-testid={`delivery-card-${d.id}`}
                    className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-3"
                  >
                    <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-bold text-slate-600">
                            {d.delivery_code}
                          </span>
                          <span
                            className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                          {d.additional_evidence_requested && (
                            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300">
                              Additional Evidence Requested
                            </span>
                          )}
                        </div>
                        <h3 className="text-base font-bold text-slate-900 mt-1">
                          {d.resource_name} — {d.expected_quantity} {d.unit}
                        </h3>
                        <p className="text-xs text-slate-600 mt-0.5">
                          Need:{' '}
                          <Link
                            href={`/needs/${d.need_id}`}
                            className="font-semibold text-teal-700 hover:underline"
                          >
                            {d.need_title || d.need_id}
                          </Link>
                          {d.branch_name ? ` • Branch: ${d.branch_name}` : ''}
                          {d.assigned_volunteer_name
                            ? ` • Volunteer: ${d.assigned_volunteer_name}`
                            : ''}
                        </p>
                      </div>
                      <div className="grid grid-cols-4 gap-2 text-center text-xs bg-slate-50 rounded-xl p-2 border border-slate-200 shrink-0">
                        <div>
                          <div className="text-[10px] text-slate-500">Expected</div>
                          <div className="font-bold text-slate-900">{d.expected_quantity}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-slate-500">Dispatched</div>
                          <div className="font-bold text-sky-800">{d.dispatched_quantity}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-slate-500">Reported (Unverified)</div>
                          <div className="font-bold text-amber-800">
                            {d.reported_delivered_quantity ?? '—'}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-slate-500">Verified Impact</div>
                          <div className="font-bold text-emerald-700">
                            {d.verified_delivered_quantity}
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <button
                        type="button"
                        data-testid={`view-delivery-detail-${d.id}`}
                        onClick={() => void openDetail(d.id)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
                      >
                        <History className="w-3.5 h-3.5" />
                        <span>Details, Evidence ({d.evidence_count}) & History</span>
                      </button>

                      {d.can_dispatch && (
                        <button
                          type="button"
                          data-testid={`dispatch-btn-${d.id}`}
                          onClick={() => {
                            setDispatchTarget(d);
                            setDispatchQty(String(d.expected_quantity));
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold"
                        >
                          <Truck className="w-3.5 h-3.5" />
                          <span>Record Dispatch</span>
                        </button>
                      )}

                      {d.can_report && (
                        <button
                          type="button"
                          data-testid={`report-btn-${d.id}`}
                          onClick={() => {
                            setReportTarget(d);
                            setReportOutcome('full');
                            setReportQty(String(d.dispatched_quantity));
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
                        >
                          <ClipboardCheck className="w-3.5 h-3.5" />
                          <span>Report Outcome</span>
                        </button>
                      )}

                      {d.can_verify && (
                        <button
                          type="button"
                          data-testid={`verify-btn-${d.id}`}
                          onClick={() => {
                            setVerifyTarget(d);
                            setVerifyDecision(
                              d.reported_outcome === 'partial' ? 'approve_partial' : 'approve_full'
                            );
                            setVerifyQty(String(d.reported_delivered_quantity ?? d.dispatched_quantity));
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                        >
                          <FileCheck2 className="w-3.5 h-3.5" />
                          <span>Verify Delivery</span>
                        </button>
                      )}

                      {d.can_reverse && (
                        <button
                          type="button"
                          data-testid={`reverse-btn-${d.id}`}
                          onClick={() => {
                            setReverseTarget(d);
                            setReverseStatus('disputed');
                            setReverseCorrectedQty(String(d.verified_delivered_quantity));
                          }}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-orange-300 bg-orange-50 hover:bg-orange-100 text-orange-900 text-xs font-semibold"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          <span>Reverse / Correct</span>
                        </button>
                      )}

                      {d.can_cancel && (
                        <button
                          type="button"
                          data-testid={`cancel-delivery-btn-${d.id}`}
                          onClick={() => setCancelTarget(d)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Cancel</span>
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        /* Verified Impact Tab */
        <div className="space-y-5" data-testid="impact-summary-panel">
          {impactSummary ? (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-white rounded-2xl border border-emerald-200 p-4">
                  <div className="text-xs font-semibold text-slate-500">
                    Verified Deliveries Count
                  </div>
                  <div className="text-2xl font-extrabold text-emerald-700 mt-1">
                    {impactSummary.total_verified_deliveries_count}
                  </div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    Partial verified: {impactSummary.partial_verified_deliveries_count}
                  </div>
                </div>
                <div className="bg-white rounded-2xl border border-teal-200 p-4">
                  <div className="text-xs font-semibold text-slate-500">
                    Total Verified Delivered Quantity
                  </div>
                  <div className="text-2xl font-extrabold text-teal-800 mt-1">
                    {impactSummary.total_verified_quantity}
                  </div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    Strictly excludes unverified/dispatched/failed/disputed/cancelled/reversed
                  </div>
                </div>
                <div className="bg-white rounded-2xl border border-slate-200 p-4">
                  <div className="text-xs font-semibold text-slate-500">
                    Excluded Non-Verified Records
                  </div>
                  <div className="text-2xl font-extrabold text-slate-800 mt-1">
                    {Object.values(impactSummary.excluded_counts).reduce((a, b) => a + b, 0)}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Dispatched: {impactSummary.excluded_counts.dispatched ?? 0} • Awaiting review:{' '}
                    {impactSummary.excluded_counts.delivered_awaiting_verification ?? 0} • Failed:{' '}
                    {impactSummary.excluded_counts.failed ?? 0} • Disputed:{' '}
                    {impactSummary.excluded_counts.disputed ?? 0} • Reversed:{' '}
                    {impactSummary.excluded_counts.reversed ?? 0}
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700">
                {impactSummary.need_affected_counts_note}
              </div>

              {/* AI Summarization Preparation Panel */}
              <div className="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                      <Sparkles className="w-4 h-4 text-indigo-600" />
                      <span>Impact Summary Draft (AI-Prepared / Deterministic Fallback)</span>
                    </h3>
                    <p className="text-xs text-slate-500">
                      Consumes only verified non-PII impact aggregates; requires officer review before
                      publication.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    data-testid="generate-impact-summary-btn"
                    onClick={() => void handleGenerateAISummary()}
                    className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
                  >
                    {busy ? 'Generating...' : 'Generate Impact Draft Summary'}
                  </button>
                </div>
                {aiDraftSummary && (
                  <div
                    data-testid="ai-impact-summary-result"
                    className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5 space-y-2 text-xs text-slate-800"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold px-2 py-0.5 rounded bg-white border border-indigo-200 text-indigo-800">
                        {aiDraftSummary.ai_generated
                          ? 'AI-Generated Draft (Review Required)'
                          : 'Deterministic Verified Fallback'}
                      </span>
                      <span className="text-slate-600">
                        AI Enabled: {aiDraftSummary.ai_enabled ? 'Yes' : 'No (Disabled)'} • Provider:{' '}
                        {aiDraftSummary.provider_id}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-slate-900">{aiDraftSummary.summary}</p>
                    <ul className="list-disc pl-5 space-y-0.5">
                      {aiDraftSummary.key_points.map((pt, i) => (
                        <li key={i}>{pt}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {/* Provenance records table */}
              <div className="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
                <h3 className="text-sm font-bold text-slate-900">
                  Verified Need Impact Provenance Records
                </h3>
                {impactSummary.records.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No human-verified impact records have been created yet.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs text-left">
                      <thead className="border-b border-slate-200 text-slate-500">
                        <tr>
                          <th className="py-2 pr-3">Delivery Code</th>
                          <th className="py-2 pr-3">Need</th>
                          <th className="py-2 pr-3">Resource</th>
                          <th className="py-2 pr-3">Verified Qty</th>
                          <th className="py-2 pr-3">Verified By</th>
                          <th className="py-2">Verified At</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {impactSummary.records.map((r) => (
                          <tr key={r.id}>
                            <td className="py-2 pr-3 font-mono font-semibold">
                              {r.delivery_code || r.delivery_id}
                            </td>
                            <td className="py-2 pr-3">{r.need_title || r.need_id}</td>
                            <td className="py-2 pr-3">
                              {r.resource_name} ({r.unit})
                            </td>
                            <td className="py-2 pr-3 font-bold text-emerald-700">
                              {r.verified_quantity} {r.is_partial ? '(Partial)' : ''}
                            </td>
                            <td className="py-2 pr-3">
                              {r.verified_by_name || r.verified_by_user_id}
                            </td>
                            <td className="py-2">{formatDate(r.verified_at)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-500">
              Verified impact metrics are not available for your current scope.
            </div>
          )}
        </div>
      )}

      {/* Detail, Evidence & Audit Modal */}
      {(detail || detailLoading) && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-5 space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h3 className="text-base font-bold text-slate-900">
                {detail ? `${detail.delivery_code} — Delivery Evidence & Audit History` : 'Loading...'}
              </h3>
              <button
                type="button"
                onClick={() => setDetail(null)}
                className="text-xs font-semibold text-slate-500 hover:text-slate-900"
              >
                Close
              </button>
            </div>
            {detail && (
              <>
                <div className="text-xs text-slate-700 space-y-1">
                  <p>
                    <span className="font-semibold">Status:</span>{' '}
                    {DELIVERY_STATUS_BADGE[detail.status]?.label || detail.status} •{' '}
                    <span className="font-semibold">Version:</span> v{detail.version}
                  </p>
                  {detail.additional_evidence_requested && detail.evidence_request_note && (
                    <p className="p-2 rounded bg-amber-50 border border-amber-200 text-amber-900">
                      <span className="font-bold">Officer Evidence Request:</span>{' '}
                      {detail.evidence_request_note}
                    </p>
                  )}
                </div>

                {/* Upload Evidence */}
                {detail.can_upload_evidence && (
                  <div className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-2">
                    <p className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                      <Upload className="w-3.5 h-3.5" />
                      <span>Attach Private Delivery Proof (JPEG, PNG, WEBP, or PDF)</span>
                    </p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                      <select
                        value={evidenceKind}
                        onChange={(e) => setEvidenceKind(e.target.value as DeliveryEvidenceKind)}
                        className="px-2.5 py-1.5 rounded border border-slate-300 bg-white"
                      >
                        <option value="confirmation_document">Delivery Confirmation Document</option>
                        <option value="photograph">Authorized Delivery Photo</option>
                        <option value="receipt_acknowledgement">Receipt / Handover Acknowledgement</option>
                        <option value="other">Other Supporting Proof</option>
                      </select>
                      <input
                        type="text"
                        value={evidenceCaption}
                        onChange={(e) => setEvidenceCaption(e.target.value)}
                        placeholder="Non-PII evidence caption (optional)"
                        className="px-2.5 py-1.5 rounded border border-slate-300 bg-white"
                      />
                    </div>
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      onChange={(e) => void handleEvidenceFileUpload(e)}
                      className="block text-xs text-slate-700"
                    />
                  </div>
                )}

                {/* Evidence List */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Uploaded Evidence ({detail.evidence_items.length})
                  </h4>
                  {detail.evidence_items.length === 0 ? (
                    <p className="text-xs text-slate-500">No evidence uploaded yet.</p>
                  ) : (
                    detail.evidence_items.map((ev) => (
                      <div
                        key={ev.id}
                        className="p-2.5 rounded-lg border border-slate-200 text-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                      >
                        <div>
                          <div className="font-semibold text-slate-900">
                            {ev.file_name} ({ev.evidence_kind}) —{' '}
                            <span className="uppercase">{ev.review_status}</span>
                          </div>
                          {ev.rejection_reason && (
                            <div className="text-rose-700 mt-0.5">
                              Rejection reason: {ev.rejection_reason}
                            </div>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5">
                          <a
                            href={apiClient.deliveries.getEvidenceFileUrl(detail.id, ev.id, true)}
                            target="_blank"
                            rel="noreferrer"
                            className="px-2.5 py-1 rounded border border-slate-300 bg-white font-semibold"
                          >
                            Download
                          </a>
                          {detail.can_verify && ev.review_status === 'pending' && (
                            <>
                              <button
                                type="button"
                                onClick={() => void handleEvidenceReview(ev.id, 'accept')}
                                className="px-2.5 py-1 rounded bg-emerald-600 text-white font-semibold"
                              >
                                Accept
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleEvidenceReview(ev.id, 'reject')}
                                className="px-2.5 py-1 rounded bg-rose-600 text-white font-semibold"
                              >
                                Reject
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* Verifications & Audit Timeline */}
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Audit & Verification History ({detail.audit_logs.length})
                  </h4>
                  <div className="space-y-1.5">
                    {detail.audit_logs.map((a) => (
                      <div
                        key={a.id}
                        className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs"
                      >
                        <div className="font-semibold text-slate-800">
                          {a.action} ({a.from_state || '—'} → {a.to_state || a.from_state || '—'})
                        </div>
                        <div className="text-slate-600">
                          Actor: {a.actor_name || a.actor_user_id} ({a.actor_role}) •{' '}
                          {formatDate(a.created_at)}
                        </div>
                        {a.reason && <div className="text-slate-700 mt-0.5">Note: {a.reason}</div>}
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Dispatch Modal */}
      {dispatchTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleDispatchSubmit}
            className="bg-white rounded-2xl max-w-md w-full p-5 space-y-3 shadow-xl text-sm"
          >
            <h3 className="font-bold text-slate-900">
              Record Dispatch — {dispatchTarget.delivery_code}
            </h3>
            <input
              type="number"
              required
              step="any"
              min="0.01"
              value={dispatchQty}
              onChange={(e) => setDispatchQty(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <input
              type="text"
              value={dispatchNotes}
              onChange={(e) => setDispatchNotes(e.target.value)}
              placeholder="Dispatch handover notes (optional)"
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDispatchTarget(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-sky-600 text-white font-semibold"
              >
                Confirm Dispatch
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Report Modal */}
      {reportTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleReportSubmit}
            className="bg-white rounded-2xl max-w-md w-full p-5 space-y-3 shadow-xl text-sm"
          >
            <h3 className="font-bold text-slate-900">
              Report Delivery Outcome — {reportTarget.delivery_code}
            </h3>
            <select
              value={reportOutcome}
              onChange={(e) => {
                const next = e.target.value as DeliveryReportedOutcome;
                setReportOutcome(next);
                if (next === 'failed') setReportQty('0');
              }}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
            >
              <option value="full">Full Delivery (Awaiting Verification)</option>
              <option value="partial">Partial Delivery (Awaiting Verification)</option>
              <option value="failed">Failed Delivery</option>
            </select>
            <input
              type="number"
              required
              step="any"
              min="0"
              value={reportQty}
              onChange={(e) => setReportQty(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <input
              type="text"
              value={reportNotes}
              onChange={(e) => setReportNotes(e.target.value)}
              placeholder="Handover / field outcome notes (no beneficiary PII)"
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReportTarget(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-semibold"
              >
                Submit Report
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Verify Modal */}
      {verifyTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleVerifySubmit}
            data-testid="verify-delivery-form"
            className="bg-white rounded-2xl max-w-md w-full p-5 space-y-3 shadow-xl text-sm"
          >
            <h3 className="font-bold text-slate-900">
              Human Officer Verification — {verifyTarget.delivery_code}
            </h3>
            <p className="text-xs text-slate-600">
              Dispatched: {verifyTarget.dispatched_quantity} {verifyTarget.unit} • Reported:{' '}
              {verifyTarget.reported_delivered_quantity ?? 0} {verifyTarget.unit}
            </p>
            <select
              value={verifyDecision}
              onChange={(e) =>
                setVerifyDecision(
                  e.target.value as
                    | 'approve_full'
                    | 'approve_partial'
                    | 'reject'
                    | 'mark_disputed'
                    | 'request_evidence'
                )
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
            >
              <option value="approve_full">Approve as Fully Delivered</option>
              <option value="approve_partial">Approve as Partially Delivered</option>
              <option value="request_evidence">Request Additional Evidence</option>
              <option value="mark_disputed">Mark Disputed</option>
              <option value="reject">Reject Reported Delivery (Failed)</option>
            </select>
            {(verifyDecision === 'approve_full' || verifyDecision === 'approve_partial') && (
              <input
                type="number"
                required
                step="any"
                min="0.01"
                value={verifyQty}
                onChange={(e) => setVerifyQty(e.target.value)}
                placeholder="Verified delivered quantity"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            )}
            <textarea
              rows={3}
              value={verifyNotes}
              onChange={(e) => setVerifyNotes(e.target.value)}
              placeholder="Officer verification notes / evidence review remarks..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setVerifyTarget(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={busy}
                data-testid="submit-verify-delivery-btn"
                className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold"
              >
                Record Decision
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Reverse / Correct Modal */}
      {reverseTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleReverseSubmit}
            className="bg-white rounded-2xl max-w-md w-full p-5 space-y-3 shadow-xl text-sm"
          >
            <h3 className="font-bold text-slate-900">
              Reverse or Correct Verification — {reverseTarget.delivery_code}
            </h3>
            <select
              value={reverseStatus}
              onChange={(e) =>
                setReverseStatus(
                  e.target.value as
                    | 'disputed'
                    | 'failed'
                    | 'delivered_awaiting_verification'
                    | 'partially_delivered'
                    | 'verified'
                )
              }
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
            >
              <option value="disputed">Reverse to Disputed (0 impact)</option>
              <option value="failed">Reverse to Failed (0 impact)</option>
              <option value="delivered_awaiting_verification">Reopen for Re-verification (0 impact)</option>
              <option value="partially_delivered">Supersede with Partial Verified Qty</option>
              <option value="verified">Supersede with Corrected Full Verified Qty</option>
            </select>
            {(reverseStatus === 'partially_delivered' || reverseStatus === 'verified') && (
              <input
                type="number"
                required
                step="any"
                min="0.01"
                value={reverseCorrectedQty}
                onChange={(e) => setReverseCorrectedQty(e.target.value)}
                placeholder="Corrected verified quantity"
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              />
            )}
            <textarea
              required
              minLength={5}
              rows={3}
              value={reverseReason}
              onChange={(e) => setReverseReason(e.target.value)}
              placeholder="Audit reason for reversing/correcting verified impact..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReverseTarget(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-orange-600 text-white font-semibold"
              >
                Confirm Reversal
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Cancel Modal */}
      {cancelTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleCancelSubmit}
            className="bg-white rounded-2xl max-w-md w-full p-5 space-y-3 shadow-xl text-sm"
          >
            <h3 className="font-bold text-slate-900">
              Cancel Delivery — {cancelTarget.delivery_code}
            </h3>
            <textarea
              required
              minLength={5}
              rows={3}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Explain why this delivery is being cancelled..."
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setCancelTarget(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-rose-600 text-white font-semibold"
              >
                Confirm Cancellation
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export default function DeliveriesPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 text-center text-sm text-slate-500">Loading deliveries workspace...</div>
      }
    >
      <DeliveriesContent />
    </Suspense>
  );
}
