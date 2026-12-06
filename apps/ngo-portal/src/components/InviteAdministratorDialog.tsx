'use client';

import React, { useState, useEffect } from 'react';
import { apiClient } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';
import type { Branch } from '@unitecare/api-client';
import { Mail, CheckCircle2, AlertCircle, X, Shield, Clock } from 'lucide-react';

interface InviteAdministratorDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  organizationId?: string;
  organizationName?: string;
  branches?: Array<{ id: string; name: string }>;
}

const roleOptions = [
  {
    code: 'ngo_owner',
    apiRoleCode: 'ngo_owner',
    name: 'NGO Co-Owner',
    scope: 'organization',
    description: 'Full organizational authority, governance policy, owner appointments, and transfers.',
  },
  {
    code: 'ngo_hq_admin',
    apiRoleCode: 'ngo_hq_admin',
    name: 'HQ Administrator',
    scope: 'organization',
    description: 'Central administrative privileges across all branches and programs.',
  },
  {
    code: 'branch_admin',
    apiRoleCode: 'branch_admin',
    name: 'Branch Administrator',
    scope: 'branch',
    description: 'Administrative control strictly bounded to the designated branch location.',
  },
  {
    code: 'needs_officer',
    apiRoleCode: 'needs_officer',
    name: 'Needs Officer (Organization / HQ)',
    scope: 'organization',
    description:
      'Reviews field submissions, manages assessment groups, prepares formal Needs, and handles approvals across all NGO branches.',
  },
  {
    code: 'needs_officer_branch',
    apiRoleCode: 'needs_officer',
    name: 'Needs Officer (Branch-Scoped)',
    scope: 'branch',
    description:
      'Restricted Needs Officer workspace strictly bounded to the designated branch.',
  },
  {
    code: 'field_coordinator',
    apiRoleCode: 'field_coordinator',
    name: 'Field Coordinator',
    scope: 'organization',
    description: 'Coordinates NGO ground workers and submits internal Field Submissions.',
  },
  {
    code: 'department_operations_manager',
    apiRoleCode: 'department_operations_manager',
    name: 'Operations Manager',
    scope: 'organization',
    description: 'Operational execution, volunteer dispatch, and resource distribution.',
  },
  {
    code: 'finance_manager',
    apiRoleCode: 'finance_manager',
    name: 'Finance Manager',
    scope: 'organization',
    description: 'Financial allocations, donation oversight, and expense verification.',
  },
  {
    code: 'volunteer',
    apiRoleCode: 'volunteer',
    name: 'Volunteer / Member',
    scope: 'organization',
    description: 'Authorized NGO member participating in field programs and community relief.',
  },
];

export function InviteAdministratorDialog({
  isOpen,
  onClose,
  onSuccess,
  organizationId: propOrgId,
  organizationName: propOrgName,
  branches: propBranches,
}: InviteAdministratorDialogProps) {
  const { organization } = useAuth();
  const orgId = propOrgId || organization?.id || '';
  const orgName = propOrgName || organization?.display_name || organization?.name || 'this organization';

  const [recipientName, setRecipientName] = useState('');
  const [email, setEmail] = useState('');
  const [roleCode, setRoleCode] = useState('branch_admin');
  const [availableBranches, setAvailableBranches] = useState<Array<{ id: string; name: string }>>(
    propBranches || [],
  );
  const [branchId, setBranchId] = useState(propBranches?.[0]?.id || '');
  const [personalMessage, setPersonalMessage] = useState('');
  const [step, setStep] = useState<'form' | 'confirm' | 'result'>('form');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{
    invitationCreated: boolean;
    deliverySuccessful: boolean;
    message: string;
  } | null>(null);

  useEffect(() => {
    if (propBranches && propBranches.length > 0) {
      setAvailableBranches(propBranches);
      setBranchId((prev) => prev || propBranches[0].id);
      return;
    }
    if (!isOpen || !orgId) return;
    let active = true;
    apiClient.organizations
      .getBranches(orgId, { limit: 100 })
      .then((res) => {
        if (!active) return;
        const mapped = (res.items || []).map((b: Branch) => ({ id: b.id, name: b.name }));
        setAvailableBranches(mapped);
        if (mapped.length > 0) {
          setBranchId((prev) => prev || mapped[0].id);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [isOpen, orgId, propBranches]);

  if (!isOpen) return null;

  const selectedRole = roleOptions.find((r) => r.code === roleCode) || roleOptions[0];
  const selectedBranch = availableBranches.find((b) => b.id === branchId);
  const isBranchScoped = selectedRole.scope === 'branch';

  const handleNext = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!orgId) {
      setError('No active organization context loaded.');
      return;
    }
    if (!email || !email.includes('@')) {
      setError('Please provide a valid recipient email address.');
      return;
    }
    if (isBranchScoped && !branchId) {
      setError('Please select a designated branch.');
      return;
    }
    setStep('confirm');
  };

  const handleConfirmSubmit = async () => {
    if (!orgId) return;
    setSubmitting(true);
    setError(null);

    try {
      const response = await apiClient.governance.issueInvitation(
        orgId,
        {
          recipient_name: recipientName.trim() || undefined,
          recipient_email: email.trim().toLowerCase(),
          email: email.trim().toLowerCase(),
          role_code: selectedRole.apiRoleCode,
          scope_type: selectedRole.scope,
          scope_id: isBranchScoped ? branchId : orgId,
          branch_id: isBranchScoped ? branchId : undefined,
          personal_message: personalMessage.trim() || undefined,
        },
      );

      setResult({
        invitationCreated: true,
        deliverySuccessful: Boolean(
          (response as any).delivery_successful ?? (response as any).delivery_success ?? true
        ),
        message: response.message,
      });
      setStep('result');
      onSuccess();
    } catch (err: unknown) {
      const errorMsg =
        err instanceof Error ? err.message : 'An error occurred while creating the invitation.';
      setError(errorMsg);
      setStep('form');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetAndClose = () => {
    setRecipientName('');
    setEmail('');
    setRoleCode('branch_admin');
    setBranchId(availableBranches[0]?.id || '');
    setPersonalMessage('');
    setStep('form');
    setError(null);
    setResult(null);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/60 backdrop-blur-sm p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg overflow-hidden border border-slate-200">
        {/* Header */}
        <div className="px-6 py-4 bg-navy-900 text-white flex items-center justify-between">
          <div className="flex items-center space-x-2.5">
            <Mail className="w-5 h-5 text-teal-400" />
            <h2 className="text-base font-semibold">Invite Administrator</h2>
          </div>
          <button
            onClick={handleResetAndClose}
            className="text-slate-400 hover:text-white transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6">
          {error && (
            <div className="mb-4 p-3 rounded-lg bg-rose-50 border border-rose-200 flex items-start space-x-2 text-rose-800 text-sm">
              <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0 text-rose-600" />
              <span>{error}</span>
            </div>
          )}

          {step === 'form' && (
            <form onSubmit={handleNext} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Prospective Member Full Name
                </label>
                <input
                  type="text"
                  placeholder="e.g. Rohit Sharma"
                  value={recipientName}
                  onChange={(e) => setRecipientName(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-900"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Recipient Email Address *
                </label>
                <input
                  type="email"
                  required
                  placeholder="name@organization.org"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-900"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Intended Administrative Role *
                </label>
                <select
                  value={roleCode}
                  onChange={(e) => setRoleCode(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-900 bg-white"
                >
                  {roleOptions.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.name} ({r.scope === 'organization' ? 'Organization-wide' : 'Branch Scope'})
                    </option>
                  ))}
                </select>
              </div>

              {isBranchScoped && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                    Designated Branch *
                  </label>
                  <select
                    value={branchId}
                    onChange={(e) => setBranchId(e.target.value)}
                    className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-900 bg-white"
                  >
                    {availableBranches.length === 0 ? (
                      <option value="">No branches available</option>
                    ) : (
                      availableBranches.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name}
                        </option>
                      ))
                    )}
                  </select>
                </div>
              )}

              {/* Permission Preview */}
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="flex items-center space-x-1.5 text-xs font-semibold text-slate-700 mb-1">
                  <Shield className="w-3.5 h-3.5 text-teal-600" />
                  <span>Permission Preview</span>
                </div>
                <p className="text-xs text-slate-600 leading-relaxed">
                  {selectedRole.description}
                </p>
              </div>

              {/* Expiration Notice */}
              <div className="flex items-center space-x-2 text-xs text-slate-500">
                <Clock className="w-3.5 h-3.5 text-amber-600 flex-shrink-0" />
                <span>
                  Invitations expire automatically after <strong>7 days</strong>.
                </span>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Personal Invitation Message (Optional)
                </label>
                <textarea
                  rows={2}
                  placeholder="Welcome to the UniteCare governance team..."
                  value={personalMessage}
                  onChange={(e) => setPersonalMessage(e.target.value)}
                  className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 text-slate-900"
                />
              </div>

              <div className="pt-2 flex justify-end space-x-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={handleResetAndClose}
                  className="px-4 py-2 text-sm font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-sm font-medium text-white bg-teal-600 hover:bg-teal-700 rounded-lg shadow-sm transition-colors"
                >
                  Continue to Confirmation
                </button>
              </div>
            </form>
          )}

          {step === 'confirm' && (
            <div className="space-y-4">
              <div className="p-4 rounded-lg bg-teal-50/60 border border-teal-200">
                <h3 className="text-sm font-semibold text-teal-900 mb-1">
                  Review & Confirm Invitation
                </h3>
                <p className="text-sm text-slate-800 font-medium">
                  Invite{' '}
                  <span className="text-teal-700 underline font-semibold">{email}</span> as{' '}
                  <span className="font-bold text-slate-900">{selectedRole.name}</span>
                  {isBranchScoped && selectedBranch ? (
                    <>
                      {' '}
                      for <span className="font-bold text-slate-900">{selectedBranch.name}</span>?
                    </>
                  ) : (
                    <> with organization-wide scope for {orgName}?</>
                  )}
                </p>
              </div>

              <div className="text-xs text-slate-500 space-y-1">
                <p>• The invitee will receive a secure single-use invitation link.</p>
                <p>• Raw cryptographic tokens are never stored in plain text.</p>
                <p>• Permissions become active only upon successful invitation acceptance.</p>
              </div>

              <div className="pt-3 flex justify-end space-x-3 border-t border-slate-100">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setStep('form')}
                  className="px-4 py-2 text-sm font-medium text-slate-600 hover:text-slate-800 hover:bg-slate-100 rounded-lg transition-colors"
                >
                  Back
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={handleConfirmSubmit}
                  className="px-4 py-2 text-sm font-medium text-white bg-teal-600 hover:bg-teal-700 rounded-lg shadow-sm transition-colors flex items-center space-x-2"
                >
                  {submitting ? (
                    <span>Issuing Invitation...</span>
                  ) : (
                    <span>Send Secure Invitation</span>
                  )}
                </button>
              </div>
            </div>
          )}

          {step === 'result' && result && (
            <div className="space-y-4 py-2">
              <div className="flex items-center space-x-3">
                <div className="w-10 h-10 rounded-full bg-teal-100 text-teal-600 flex items-center justify-center">
                  <CheckCircle2 className="w-6 h-6" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">
                    Invitation Issued Successfully
                  </h3>
                  <p className="text-xs text-slate-500">Record created in governance audit log</p>
                </div>
              </div>

              <div className="space-y-2 pt-2">
                <div className="p-3 rounded-lg border border-slate-200 bg-slate-50 flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700">Invitation State:</span>
                  <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-semibold">
                    PENDING
                  </span>
                </div>

                <div className="p-3 rounded-lg border border-slate-200 bg-slate-50 flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700">Notification Delivery:</span>
                  <span
                    className={`px-2 py-0.5 rounded-full font-semibold ${
                      result.deliverySuccessful
                        ? 'bg-teal-100 text-teal-800'
                        : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    {result.deliverySuccessful ? 'Email Notification Dispatched' : 'Queued in Outbox'}
                  </span>
                </div>
              </div>

              <div className="pt-4 flex justify-end">
                <button
                  type="button"
                  onClick={handleResetAndClose}
                  className="px-5 py-2 text-sm font-medium text-white bg-navy-900 hover:bg-navy-800 rounded-lg transition-colors"
                >
                  Done
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

