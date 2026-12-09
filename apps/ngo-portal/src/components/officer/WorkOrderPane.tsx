'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  Loader2,
  Lock,
  Plus,
  ShieldCheck,
  Trash2,
  Unlock,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type FieldSubmissionDetail,
  type NeedResourceRequirement,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { readPortalAiPreference } from '@/lib/ai-preferences';
import { InventoryAssistancePanel } from './InventoryAssistancePanel';
import type { InvestigationTabKey } from './WorkflowStepper';
import {
  CATEGORY_LABELS,
  WORKFLOW_STATUS_LABELS,
  WORKFLOW_STATUS_STYLES,
  formatOfficerDateTime,
} from './officer-utils';

export interface WorkOrderPaneProps {
  submission: FieldSubmissionDetail;
  onUpdated: (updated: FieldSubmissionDetail) => void;
  onJumpToTab: (tab: InvestigationTabKey) => void;
}

export function WorkOrderPane({
  submission,
  onUpdated,
  onJumpToTab,
}: WorkOrderPaneProps) {
  const readiness = submission.work_order_readiness;
  const isLocked = !(readiness?.is_unlocked ?? false);
  const existingWorkOrder = submission.linked_work_order;
  const isFood = submission.category === 'food_and_nutrition';
  const isMedical = submission.category === 'healthcare';

  const defaultItems = useMemo<NeedResourceRequirement[]>(() => {
    if (existingWorkOrder?.required_resources?.length) {
      return existingWorkOrder.required_resources;
    }
    if (isFood && submission.domain_verification_data?.food_details?.food_items_needed?.length) {
      return submission.domain_verification_data.food_details.food_items_needed;
    }
    if (
      isMedical &&
      submission.domain_verification_data?.medical_details?.medical_items_needed?.length
    ) {
      return submission.domain_verification_data.medical_details.medical_items_needed;
    }
    return isFood
      ? [{ name: 'Dry Ration Kit (Rice, Dal, Oil)', quantity: 25, unit: 'kits' }]
      : isMedical
      ? [{ name: 'Essential Medicine / Clinical Supply Pack', quantity: 1, unit: 'units' }]
      : [{ name: 'Verified Relief Assistance Pack', quantity: 10, unit: 'units' }];
  }, [existingWorkOrder, isFood, isMedical, submission.domain_verification_data]);

  const [title, setTitle] = useState(submission.title);
  const [requiredItems, setRequiredItems] = useState<NeedResourceRequirement[]>(defaultItems);
  const [contributedItems, setContributedItems] = useState<NeedResourceRequirement[]>(
    existingWorkOrder?.contributed_resources || []
  );
  const [newName, setNewName] = useState('');
  const [newQty, setNewQty] = useState('10');
  const [newUnit, setNewUnit] = useState(isFood ? 'kits' : 'units');
  const [newContribQty, setNewContribQty] = useState('0');
  const [clinicalRef, setClinicalRef] = useState(
    existingWorkOrder?.clinical_reference || submission.clinical_reviewer_name || ''
  );
  const [allocationPlan, setAllocationPlan] = useState(existingWorkOrder?.allocation_plan || '');
  const [dispatchNotes, setDispatchNotes] = useState(
    existingWorkOrder?.dispatch_readiness_notes || ''
  );
  const [approvalReason, setApprovalReason] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    setTitle(submission.title);
    setRequiredItems(defaultItems);
    setContributedItems(existingWorkOrder?.contributed_resources || []);
    setClinicalRef(
      existingWorkOrder?.clinical_reference || submission.clinical_reviewer_name || ''
    );
    setAllocationPlan(existingWorkOrder?.allocation_plan || '');
    setDispatchNotes(existingWorkOrder?.dispatch_readiness_notes || '');
    setError(null);
    setSuccessMsg(null);
  }, [submission.id, submission.title, submission.clinical_reviewer_name, defaultItems, existingWorkOrder]);

  const handleAddItem = () => {
    const qty = Number(newQty);
    const contrib = Number(newContribQty || 0);
    if (!newName.trim() || !newUnit.trim() || !Number.isFinite(qty) || qty <= 0) {
      setError('Enter item name, positive quantity, and unit.');
      return;
    }
    setError(null);
    const trimmedName = newName.trim();
    const trimmedUnit = newUnit.trim();
    setRequiredItems((prev) => [...prev, { name: trimmedName, quantity: qty, unit: trimmedUnit }]);
    if (Number.isFinite(contrib) && contrib > 0) {
      setContributedItems((prev) => [
        ...prev,
        { name: trimmedName, quantity: contrib, unit: trimmedUnit },
      ]);
    }
    setNewName('');
  };

  const unmetSummary = useMemo(() => {
    const contribMap = new Map<string, number>();
    for (const c of contributedItems) {
      const key = `${c.name.trim().toLowerCase()}__${c.unit.trim().toLowerCase()}`;
      contribMap.set(key, (contribMap.get(key) || 0) + c.quantity);
    }
    return requiredItems.map((req) => {
      const key = `${req.name.trim().toLowerCase()}__${req.unit.trim().toLowerCase()}`;
      const committed = contribMap.get(key) || 0;
      const unmet = Math.max(0, req.quantity - committed);
      return { ...req, committed, unmet };
    });
  }, [requiredItems, contributedItems]);

  const handleApproveWorkOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await apiClient.needsOfficer.approveSubmissionWorkOrder(submission.id, {
        title: title.trim() || submission.title,
        description: submission.description,
        urgency: submission.urgency,
        required_resources: requiredItems,
        contributed_resources: contributedItems,
        clinical_reference: isMedical ? clinicalRef.trim() || undefined : undefined,
        allocation_plan: allocationPlan.trim() || undefined,
        dispatch_readiness_notes: dispatchNotes.trim() || undefined,
        approval_reason: approvalReason.trim() || undefined,
      });
      onUpdated(updated);
      setSuccessMsg(
        updated.linked_work_order?.workflow_status === 'approved'
          ? 'Work Order approved and handed off to My Active Needs.'
          : 'Work Order recorded and routed under NGO approval policy.'
      );
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to approve NGO Work Order.'));
    } finally {
      setSubmitting(false);
    }
  };

  const tabForCheckCode = (code: string): InvestigationTabKey => {
    if (code === 'duplicate_reviewed') return 'duplicates';
    if (code === 'evidence_verified') return 'evidence';
    if (code === 'contact_verified') return 'contact';
    return 'verification';
  };

  return (
    <aside
      data-testid="officer-work-order-pane"
      className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden flex flex-col"
    >
      <div className="px-4 py-3 border-b border-slate-200 bg-slate-50/70 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {isLocked ? (
            <Lock className="w-4 h-4 text-amber-600 shrink-0" />
          ) : (
            <Unlock className="w-4 h-4 text-emerald-600 shrink-0" />
          )}
          <div>
            <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
              Final NGO Work Order
            </h2>
            <p className="text-[11px] text-slate-500">
              {CATEGORY_LABELS[(submission.category || 'other') as keyof typeof CATEGORY_LABELS]}
            </p>
          </div>
        </div>
        {existingWorkOrder && (
          <span
            className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${
              WORKFLOW_STATUS_STYLES[existingWorkOrder.workflow_status]
            }`}
          >
            {WORKFLOW_STATUS_LABELS[existingWorkOrder.workflow_status]}
          </span>
        )}
      </div>

      <div className="p-4 space-y-4 text-xs">
        {error && (
          <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}
        {successMsg && (
          <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{successMsg}</span>
          </div>
        )}

        {/* Verification Lock Banner & Checklist */}
        {isLocked && readiness && (
          <div
            data-testid="work-order-locked-banner"
            className="p-3 rounded-xl bg-amber-50 border border-amber-200 space-y-2.5"
          >
            <div className="flex items-start gap-2">
              <Lock className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
              <div>
                <p className="font-bold text-amber-900">
                  Work Order Locked Until Verification Completes
                </p>
                <p className="text-[11px] text-amber-800 mt-0.5">
                  Complete the required verification checks below before approving a formal NGO
                  Work Order.
                </p>
              </div>
            </div>

            <ul className="space-y-1.5">
              {readiness.checks.map((chk) => (
                <li
                  key={chk.code}
                  className="flex items-start justify-between gap-2 bg-white/80 rounded-lg px-2.5 py-1.5 border border-amber-100"
                >
                  <div className="min-w-0">
                    <p
                      className={`font-semibold text-[11px] ${
                        chk.passed ? 'text-emerald-800' : 'text-slate-800'
                      }`}
                    >
                      {chk.passed ? '✓ ' : '○ '}
                      {chk.label}
                    </p>
                    <p className="text-[10px] text-slate-500">{chk.detail}</p>
                  </div>
                  {!chk.passed && (
                    <button
                      type="button"
                      onClick={() => onJumpToTab(tabForCheckCode(chk.code))}
                      className="text-[10px] font-semibold text-teal-700 hover:underline shrink-0"
                    >
                      Verify
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Existing Approved / Pending Work Order Card */}
        {existingWorkOrder && (
          <div
            data-testid="existing-work-order-summary"
            className="p-3 rounded-xl bg-teal-50/70 border border-teal-200 space-y-2"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-teal-900 flex items-center gap-1.5">
                <ClipboardCheck className="w-4 h-4" />
                Work Order Linked
              </span>
              <Link
                href={
                  existingWorkOrder.workflow_status === 'approved'
                    ? '/needs/active'
                    : `/officer/approvals/${existingWorkOrder.need_id}`
                }
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-teal-800 hover:underline"
              >
                <span>
                  {existingWorkOrder.workflow_status === 'approved'
                    ? 'Open My Active Needs'
                    : 'Open Approval Queue'}
                </span>
                <ExternalLink className="w-3 h-3" />
              </Link>
            </div>
            {existingWorkOrder.work_order_approved_at && (
              <p className="text-[11px] text-teal-800">
                Approved by {existingWorkOrder.work_order_approved_by_name || 'Officer'} on{' '}
                {formatOfficerDateTime(existingWorkOrder.work_order_approved_at)}
              </p>
            )}
            <p className="text-[11px] text-slate-600">
              Active partner/NGO collaborations: {existingWorkOrder.collaborations_count}
            </p>
          </div>
        )}

        {/* Work Order Form */}
        <form onSubmit={handleApproveWorkOrder} className="space-y-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Work Order Title
            </label>
            <input
              type="text"
              value={title}
              disabled={isLocked || submitting}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
            />
          </div>

          <div className="space-y-2">
              <p className="text-[11px] font-semibold text-slate-700">
              {isFood
                ? 'Food Ration / Kit Allocation & Unmet Need'
                : isMedical
                ? 'Medical / Clinical Items & Support Breakdown'
                : 'Operational Resource Breakdown'}
            </p>
            <InventoryAssistancePanel
              submissionId={submission.id}
              branchId={submission.branch_id || null}
              category={submission.category || 'other'}
              urgency={submission.urgency}
              operationalSummary={`${submission.title}. ${submission.description}`.trim()}
              affectedPeopleCount={submission.affected_people_count ?? null}
              affectedFamiliesCount={submission.affected_families_count ?? null}
              aiAssistEnabled={readPortalAiPreference()}
              disabled={isLocked || submitting}
              onAddResource={(item) => setRequiredItems((prev) => [...prev, item])}
            />
            <div className="space-y-1.5">
              {unmetSummary.map((item, idx) => (
                <div
                  key={`${item.name}-${idx}`}
                  className="p-2 rounded-lg border border-slate-200 bg-slate-50 flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-800 truncate">{item.name}</p>
                    <p className="text-[10px] text-slate-600">
                      Required: <strong>{item.quantity}</strong> {item.unit} • NGO Committed:{' '}
                      <strong>{item.committed}</strong> • Unmet Gap:{' '}
                      <strong className={item.unmet > 0 ? 'text-amber-700' : 'text-emerald-700'}>
                        {item.unmet} {item.unit}
                      </strong>
                    </p>
                  </div>
                  {!isLocked && (
                    <button
                      type="button"
                      onClick={() =>
                        setRequiredItems((prev) => prev.filter((_, i) => i !== idx))
                      }
                      aria-label={`Remove ${item.name}`}
                      className="text-slate-400 hover:text-rose-600 p-0.5"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              ))}
            </div>

            {!isLocked && (
              <div className="p-2.5 rounded-lg border border-dashed border-slate-300 space-y-2 bg-white">
                <input
                  type="text"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder={isFood ? 'e.g. Family Dry Ration Kit' : 'e.g. Pediatric Amoxicillin'}
                  className="w-full px-2 py-1 text-xs rounded border border-slate-300"
                />
                <div className="grid grid-cols-3 gap-1.5">
                  <input
                    type="number"
                    min="1"
                    value={newQty}
                    onChange={(e) => setNewQty(e.target.value)}
                    aria-label="Required quantity"
                    placeholder="Req"
                    className="px-2 py-1 text-xs rounded border border-slate-300"
                  />
                  <input
                    type="number"
                    min="0"
                    value={newContribQty}
                    onChange={(e) => setNewContribQty(e.target.value)}
                    aria-label="Committed quantity"
                    placeholder="Contrib"
                    className="px-2 py-1 text-xs rounded border border-slate-300"
                  />
                  <input
                    type="text"
                    value={newUnit}
                    onChange={(e) => setNewUnit(e.target.value)}
                    aria-label="Unit"
                    placeholder="unit"
                    className="px-2 py-1 text-xs rounded border border-slate-300"
                  />
                </div>
                <button
                  type="button"
                  onClick={handleAddItem}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-900 text-white text-[11px] font-semibold hover:bg-slate-800"
                >
                  <Plus className="w-3 h-3" /> Add Item
                </button>
              </div>
            )}
          </div>

          {isMedical && (
            <div>
              <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                Clinical Review / Referral Reference
              </label>
              <input
                type="text"
                disabled={isLocked || submitting}
                value={clinicalRef}
                onChange={(e) => setClinicalRef(e.target.value)}
                placeholder="Clinician or partner hospital ref..."
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
              />
            </div>
          )}

          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Allocation &amp; Distribution Plan
            </label>
            <textarea
              rows={2}
              disabled={isLocked || submitting}
              value={allocationPlan}
              onChange={(e) => setAllocationPlan(e.target.value)}
              placeholder={
                isFood
                  ? 'Distribution window, point of delivery, or cold-chain/dry storage notes...'
                  : 'Clinic coordination, prescription verification, or medical kit dispatch notes...'
              }
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Inventory &amp; Dispatch Readiness Note
            </label>
            <input
              type="text"
              disabled={isLocked || submitting}
              value={dispatchNotes}
              onChange={(e) => setDispatchNotes(e.target.value)}
              placeholder="Ready for inventory allocation in Active Needs..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-700 mb-1">
              Officer Authorization Note (Audit Trail)
            </label>
            <input
              type="text"
              disabled={isLocked || submitting}
              value={approvalReason}
              onChange={(e) => setApprovalReason(e.target.value)}
              placeholder="Reason / confirmation for audit log..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs disabled:bg-slate-50"
            />
          </div>

          <p className="text-[10px] text-slate-500 leading-relaxed">
            Work Order approval authorizes formal fulfillment under your NGO&apos;s approval
            policy. Inventory reservation &amp; physical dispatch occur separately in{' '}
            <strong>My Active Needs</strong>.
          </p>

          <button
            type="submit"
            disabled={isLocked || submitting || requiredItems.length === 0}
            data-testid="approve-work-order-btn"
            className="w-full inline-flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-xs disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
          >
            {submitting ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <ShieldCheck className="w-4 h-4" />
            )}
            <span>
              {existingWorkOrder ? 'Update & Approve Work Order' : 'Approve Work Order'}
            </span>
          </button>
        </form>
      </div>
    </aside>
  );
}
