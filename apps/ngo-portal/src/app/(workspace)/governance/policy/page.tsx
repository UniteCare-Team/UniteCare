'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import type {
  GovernancePolicyDTO,
  ApprovalMode,
  NgoNeedApprovalPolicyDTO,
} from '@unitecare/api-client';
import { CheckCircle2, ShieldCheck, AlertCircle, Save } from 'lucide-react';

const approvalModes: { mode: ApprovalMode; title: string; description: string }[] = [
  {
    mode: 'single',
    title: 'Single Approver',
    description: 'Any single active organization owner can grant organization-level approval.',
  },
  {
    mode: 'parallel',
    title: 'Parallel Approval',
    description: 'All active owners review simultaneously; unanimous organizational consent required.',
  },
  {
    mode: 'quorum',
    title: 'Quorum Majority',
    description: 'A predefined minimum number of active owners must record positive votes.',
  },
  {
    mode: 'sequential',
    title: 'Sequential Approval',
    description: 'Transfers require sequential review starting with primary representative.',
  },
];

export default function GovernancePolicyPage() {
  const { organization, isLoading: authLoading } = useAuth();
  const { t } = useLanguage();
  const orgId = organization?.id;

  const [policy, setPolicy] = useState<GovernancePolicyDTO | null>(null);
  const [selectedMode, setSelectedMode] = useState<ApprovalMode>('single');
  const [quorum, setQuorum] = useState<number>(1);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(
    null,
  );
  const [needPolicy, setNeedPolicy] = useState<NgoNeedApprovalPolicyDTO | null>(null);
  const [savingNeedPolicy, setSavingNeedPolicy] = useState(false);
  const [needPolicyFeedback, setNeedPolicyFeedback] = useState<{
    type: 'success' | 'error';
    message: string;
  } | null>(null);

  const loadPolicy = useCallback(async () => {
    if (!orgId) return;
    try {
      const current = await apiClient.governance.getPolicy(orgId);
      setPolicy(current);
      if (current?.approvalMode) {
        setSelectedMode(current.approvalMode);
      }
      if (current?.requiredQuorum) {
        setQuorum(current.requiredQuorum);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load governance policy.';
      setFeedback({ type: 'error', message: msg });
    }
    try {
      if (typeof apiClient.needsOfficer?.getApprovalPolicy === 'function') {
        const np = await apiClient.needsOfficer.getApprovalPolicy();
        setNeedPolicy(np);
      }
    } catch {
      // Optional for users without policy read access
    }
  }, [orgId]);

  useEffect(() => {
    if (orgId) {
      loadPolicy();
    }
  }, [orgId, loadPolicy]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!orgId) {
      setFeedback({ type: 'error', message: 'Sign in with an approved NGO owner account first.' });
      return;
    }
    setSaving(true);
    setFeedback(null);

    try {
      const updated = await apiClient.governance.updatePolicy(orgId, {
        approval_mode: selectedMode,
        required_quorum: selectedMode === 'quorum' ? quorum : 1,
      });

      setPolicy(updated);
      setFeedback({
        type: 'success',
        message: `Governance policy successfully updated to Version ${updated.version}.`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to update governance policy.';
      setFeedback({ type: 'error', message: msg });
    } finally {
      setSaving(false);
    }
  };

  const handleSaveNeedPolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!needPolicy) return;
    setSavingNeedPolicy(true);
    setNeedPolicyFeedback(null);
    try {
      const updated = await apiClient.needsOfficer.updateApprovalPolicy({
        ordinary_required_approvers: needPolicy.ordinary_required_approvers,
        sensitive_required_approvers: needPolicy.sensitive_required_approvers,
        require_additional_approval_for_critical:
          needPolicy.require_additional_approval_for_critical,
        high_manpower_threshold: needPolicy.high_manpower_threshold ?? null,
        allow_ngo_admin_additional_approval: needPolicy.allow_ngo_admin_additional_approval,
        allow_self_approval_ordinary: needPolicy.allow_self_approval_ordinary,
      });
      setNeedPolicy(updated);
      setNeedPolicyFeedback({
        type: 'success',
        message: 'Formal Need approval policy updated successfully.',
      });
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : 'Failed to update Need approval policy.';
      setNeedPolicyFeedback({ type: 'error', message: msg });
    } finally {
      setSavingNeedPolicy(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          {t.governance_policy_title || 'Governance Policy Configuration'}
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          {t.governance_policy_subtitle ||
            'Define approval requirements, quorum rules, and voting modes for high-privilege organizational operations.'}
        </p>
      </div>

      {!authLoading && !orgId && (
        <div className="p-4 rounded-xl border bg-amber-50 border-amber-200 text-amber-900 text-sm">
          Sign in with an approved NGO organization account to view or update governance policies.
        </div>
      )}

      {feedback && (
        <div
          className={`p-4 rounded-xl border flex items-start space-x-3 text-sm ${
            feedback.type === 'success'
              ? 'bg-teal-50 border-teal-200 text-teal-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          <span>{feedback.message}</span>
        </div>
      )}

      {/* Policy Card */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-6">
        <div className="flex items-center justify-between pb-4 border-b border-slate-200">
          <div>
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
              Active Policy
            </span>
            <h2 className="text-lg font-bold text-slate-900 mt-0.5">
              Policy Version {policy?.version ?? 1}
            </h2>
          </div>
          <span className="px-3 py-1 rounded-full text-xs font-semibold bg-teal-50 text-teal-700 border border-teal-200">
            Immutable Historical Retention
          </span>
        </div>

        <form onSubmit={handleSave} className="space-y-6">
          <div>
            <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-3">
              Approval Mode *
            </label>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {approvalModes.map((item) => {
                const isSelected = selectedMode === item.mode;
                const handleSaveNeedPolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!needPolicy) return;
    setSavingNeedPolicy(true);
    setNeedPolicyFeedback(null);
    try {
      const updated = await apiClient.needsOfficer.updateApprovalPolicy({
        ordinary_required_approvers: needPolicy.ordinary_required_approvers,
        sensitive_required_approvers: needPolicy.sensitive_required_approvers,
        require_additional_approval_for_critical:
          needPolicy.require_additional_approval_for_critical,
        high_manpower_threshold: needPolicy.high_manpower_threshold ?? null,
        allow_ngo_admin_additional_approval: needPolicy.allow_ngo_admin_additional_approval,
        allow_self_approval_ordinary: needPolicy.allow_self_approval_ordinary,
      });
      setNeedPolicy(updated);
      setNeedPolicyFeedback({
        type: 'success',
        message: 'Formal Need approval policy updated successfully.',
      });
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : 'Failed to update Need approval policy.';
      setNeedPolicyFeedback({ type: 'error', message: msg });
    } finally {
      setSavingNeedPolicy(false);
    }
  };

  return (
                  <div
                    key={item.mode}
                    onClick={() => setSelectedMode(item.mode)}
                    className={`p-4 rounded-xl border-2 cursor-pointer transition-all ${
                      isSelected
                        ? 'border-teal-600 bg-teal-50/40 shadow-sm'
                        : 'border-slate-200 hover:border-slate-300 bg-white'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="font-semibold text-slate-900 text-sm">{item.title}</span>
                      {isSelected && <CheckCircle2 className="w-4 h-4 text-teal-600" />}
                    </div>
                    <p className="text-xs text-slate-600 leading-relaxed">{item.description}</p>
                  </div>
                );
              })}
            </div>
          </div>

          {selectedMode === 'quorum' && (
            <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-2">
              <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider">
                Required Quorum (Number of Owners) *
              </label>
              <input
                type="number"
                min={1}
                max={10}
                value={quorum}
                onChange={(e) => setQuorum(parseInt(e.target.value) || 1)}
                className="w-32 px-3 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 bg-white"
              />
              <p className="text-xs text-slate-500">
                Minimum positive owner approvals required before escalating to platform review.
              </p>
            </div>
          )}

          <div className="p-4 bg-amber-50 rounded-xl border border-amber-200 space-y-1.5 text-xs text-amber-900">
            <div className="flex items-center space-x-1.5 font-bold">
              <ShieldCheck className="w-4 h-4 text-amber-700" />
              <span>Mandatory Security Constraint</span>
            </div>
            <p>
              In accordance with platform regulations, platform administrator review is strictly
              required on all ownership transfers regardless of internal NGO governance policy.
            </p>
          </div>

          <div className="pt-4 border-t border-slate-200 flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-medium text-sm shadow-sm transition-colors"
            >
              <Save className="w-4 h-4" />
              <span>{saving ? 'Updating Policy...' : 'Save Policy Changes'}</span>
            </button>
          </div>
        </form>
      </div>

      {/* Need Approval Policy Configuration (WP7) */}
      {needPolicy && (
        <div
          data-testid="need-approval-policy-section"
          className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
        >
          <div className="p-6 border-b border-slate-200 bg-slate-50">
            <h2 className="text-base font-bold text-slate-900">
              Formal Need Approval Policy (Needs Officer Workspace)
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Configure when formal Community Needs require one authorized Needs Officer or an
              additional second approver before entering My Active Needs.
            </p>
          </div>
          <form onSubmit={handleSaveNeedPolicy} className="p-6 space-y-4">
            {needPolicyFeedback && (
              <div
                className={`p-3 rounded-lg border text-xs flex items-center gap-2 ${
                  needPolicyFeedback.type === 'success'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                {needPolicyFeedback.type === 'success' ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                ) : (
                  <AlertCircle className="w-4 h-4 shrink-0" />
                )}
                <span>{needPolicyFeedback.message}</span>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label
                  htmlFor="ordinary-approvers"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  Ordinary Needs Approvers Required
                </label>
                <select
                  id="ordinary-approvers"
                  value={needPolicy.ordinary_required_approvers}
                  onChange={(e) =>
                    setNeedPolicy({
                      ...needPolicy,
                      ordinary_required_approvers: Number(e.target.value),
                    })
                  }
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white"
                >
                  <option value={1}>1 Authorized Needs Officer (Default)</option>
                  <option value={2}>2 Distinct Approvers</option>
                </select>
              </div>
              <div>
                <label
                  htmlFor="sensitive-approvers"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  Sensitive / High-Impact Approvers Required
                </label>
                <select
                  id="sensitive-approvers"
                  value={needPolicy.sensitive_required_approvers}
                  onChange={(e) =>
                    setNeedPolicy({
                      ...needPolicy,
                      sensitive_required_approvers: Number(e.target.value),
                    })
                  }
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white"
                >
                  <option value={1}>1 Approver</option>
                  <option value={2}>2 Distinct Approvers (Default)</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
              <div>
                <label
                  htmlFor="manpower-threshold"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  High-Manpower Escalation Threshold (People)
                </label>
                <input
                  id="manpower-threshold"
                  type="number"
                  min={1}
                  value={needPolicy.high_manpower_threshold ?? ''}
                  onChange={(e) =>
                    setNeedPolicy({
                      ...needPolicy,
                      high_manpower_threshold: e.target.value ? Number(e.target.value) : null,
                    })
                  }
                  placeholder="e.g. 25 (blank to disable)"
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-300 bg-white"
                />
              </div>
              <div className="space-y-2 pt-2">
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={needPolicy.require_additional_approval_for_critical}
                    onChange={(e) =>
                      setNeedPolicy({
                        ...needPolicy,
                        require_additional_approval_for_critical: e.target.checked,
                      })
                    }
                    className="rounded border-slate-300 text-teal-600"
                  />
                  <span>Require additional approver for Critical urgency Needs</span>
                </label>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={needPolicy.allow_ngo_admin_additional_approval}
                    onChange={(e) =>
                      setNeedPolicy({
                        ...needPolicy,
                        allow_ngo_admin_additional_approval: e.target.checked,
                      })
                    }
                    className="rounded border-slate-300 text-teal-600"
                  />
                  <span>Allow NGO Admin / Owner to act as second approver</span>
                </label>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={needPolicy.allow_self_approval_ordinary}
                    onChange={(e) =>
                      setNeedPolicy({
                        ...needPolicy,
                        allow_self_approval_ordinary: e.target.checked,
                      })
                    }
                    className="rounded border-slate-300 text-teal-600"
                  />
                  <span>Allow drafting officer to approve ordinary single-step Needs</span>
                </label>
              </div>
            </div>

            <div className="pt-3 border-t border-slate-200 flex justify-end">
              <button
                type="submit"
                disabled={savingNeedPolicy}
                data-testid="save-need-policy-btn"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
              >
                <Save className="w-3.5 h-3.5" />
                <span>{savingNeedPolicy ? 'Saving...' : 'Save Need Approval Policy'}</span>
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

