'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import type { GovernancePolicyDTO, ApprovalMode } from '@unitecare/api-client';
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
    </div>
  );
}

