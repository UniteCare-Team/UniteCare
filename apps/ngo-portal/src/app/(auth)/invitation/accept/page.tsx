'use client';

import React, { useState, useEffect, Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import { apiClient } from '@/lib/api';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import {
  CheckCircle2,
  AlertCircle,
  Shield,
  KeyRound,
  Building2,
  ArrowRight,
  Lock,
} from 'lucide-react';

function InvitationAcceptContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get('token') || '';

  const [loading, setLoading] = useState(true);
  const [details, setDetails] = useState<{
    recipientName?: string | null;
    recipientEmail: string;
    intendedRole: string;
    organizationName: string;
    branchName?: string;
    isValid: boolean;
    isExpired: boolean;
  } | null>(null);

  const [hasExistingAccount, setHasExistingAccount] = useState(false);
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [declining, setDeclining] = useState(false);
  const [declined, setDeclined] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<boolean>(false);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      setError('No invitation token provided in the URL.');
      return;
    }

    const loadDetails = async () => {
      try {
        const res: any = await apiClient.invitations.getDetails(token);
        const inv = res?.invitation ?? res;
        if (!inv || (res?.is_valid === false && !inv.recipientEmail && !inv.recipient_email)) {
          throw new Error(res?.message || 'Invalid invitation token.');
        }
        setHasExistingAccount(Boolean(res?.has_existing_account ?? inv?.hasExistingAccount));
        setDetails({
          recipientName: inv.recipientName ?? inv.recipient_name ?? null,
          recipientEmail: inv.recipientEmail ?? inv.recipient_email ?? '',
          intendedRole: inv.intendedRole ?? inv.intended_role ?? 'branch_admin',
          organizationName:
            inv.organizationName ??
            inv.organization_name ??
            `Organization ${(inv.organizationId ?? inv.organization_id ?? '').slice(0, 8)}`,
          branchName: (inv.branchId ?? inv.branch_id)
            ? inv.branchName ??
              inv.branch_name ??
              `Branch ${(inv.branchId ?? inv.branch_id).slice(0, 8)}`
            : undefined,
          isValid: Boolean(res.is_valid ?? true),
          isExpired: Boolean(res.is_expired ?? (res.reason === 'expired')),
        });
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : 'Invalid or expired invitation token.');
      } finally {
        setLoading(false);
      }
    };

    loadDetails();
  }, [token]);

  const handlePasswordSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (password.length > 128) {
      setError('Password cannot exceed 128 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setSubmitting(true);
    try {
      await apiClient.invitations.setupPassword({
        token,
        password,
      });
      setSuccess(true);
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Failed to redeem invitation token.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleAcceptExisting = async () => {
    setSubmitting(true);
    setError(null);

    try {
      await apiClient.invitations.accept(token);
      setSuccess(true);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to accept invitation with current account.';
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeclineInvitation = async () => {
    setDeclining(true);
    setError(null);
    try {
      await apiClient.invitations.reject(token);
      setDeclined(true);
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Failed to decline invitation.'));
    } finally {
      setDeclining(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <div className="bg-white p-8 rounded-xl shadow-sm border border-slate-200 text-center space-y-3">
          <div className="w-8 h-8 border-2 border-teal-600 border-t-transparent rounded-full animate-spin mx-auto"></div>
          <p className="text-sm font-medium text-slate-600">Validating secure invitation token...</p>
        </div>
      </div>
    );
  }

  if (declined) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <div className="bg-white p-8 rounded-2xl shadow-xl border border-slate-200 max-w-md w-full text-center space-y-5">
          <div className="w-16 h-16 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center mx-auto">
            <Shield className="w-8 h-8" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Invitation Declined</h1>
            <p className="text-xs text-slate-500 mt-1">
              You have declined the invitation to join {details?.organizationName}. No roles or permissions were granted.
            </p>
          </div>
          <a
            href="/login"
            className="w-full inline-flex items-center justify-center space-x-2 py-2.5 px-4 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-sm transition-colors"
          >
            <span>Return to Sign In</span>
          </a>
        </div>
      </div>
    );
  }

  if (success) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <div className="bg-white p-8 rounded-2xl shadow-xl border border-slate-200 max-w-md w-full text-center space-y-5">
          <div className="w-16 h-16 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center mx-auto">
            <CheckCircle2 className="w-10 h-10" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Invitation Accepted!</h1>
            <p className="text-xs text-slate-500 mt-1">
              Your administrative credentials and role grants are now active.
            </p>
          </div>

          <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 text-left text-xs space-y-2">
            <div className="flex justify-between">
              <span className="text-slate-500">Organization:</span>
              <span className="font-semibold text-slate-800">{details?.organizationName}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Role Granted:</span>
              <span className="font-semibold text-slate-800 capitalize">
                {details?.intendedRole.replace(/_/g, ' ')}
              </span>
            </div>
            {details?.branchName && (
              <div className="flex justify-between">
                <span className="text-slate-500">Branch:</span>
                <span className="font-semibold text-slate-800">{details.branchName}</span>
              </div>
            )}
          </div>

          <a
            href={
              details?.intendedRole
                ? `/login?category=${encodeURIComponent(details.intendedRole)}`
                : '/login'
            }
            className="w-full inline-flex items-center justify-center space-x-2 py-3 px-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm shadow-md transition-colors"
          >
            <span>Sign In to NGO Portal</span>
            <ArrowRight className="w-4 h-4" />
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl shadow-xl border border-slate-200 max-w-lg w-full overflow-hidden">
        {/* Banner */}
        <div className="bg-navy-900 px-8 py-6 text-white text-center space-y-2">
          <div className="w-12 h-12 rounded-xl bg-teal-600 flex items-center justify-center mx-auto text-white">
            <Building2 className="w-6 h-6" />
          </div>
          <h1 className="text-lg font-bold">UniteCare Governance Invitation</h1>
          <p className="text-xs text-slate-300">
            You have been invited to join the administrative team of{' '}
            <span className="font-semibold text-teal-400">{details?.organizationName}</span>
          </p>
        </div>

        {/* Content */}
        <div className="p-8 space-y-6">
          {error && (
            <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 flex items-start space-x-2.5 text-rose-800 text-xs">
              <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0 text-rose-600" />
              <span>{error}</span>
            </div>
          )}

          {/* Invitation Details Summary */}
          <div className="p-4 bg-teal-50/50 rounded-xl border border-teal-100 space-y-2 text-xs">
            {details?.recipientName && (
              <div className="flex justify-between">
                <span className="text-slate-500">Prospective Member:</span>
                <span className="font-semibold text-slate-800">{details.recipientName}</span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-slate-500">Invited Email:</span>
              <span className="font-semibold text-slate-800">{details?.recipientEmail}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Designated Role:</span>
              <span className="font-semibold text-slate-800 capitalize">
                {details?.intendedRole.replace(/_/g, ' ')}
              </span>
            </div>
            {details?.branchName && (
              <div className="flex justify-between">
                <span className="text-slate-500">Scope:</span>
                <span className="font-semibold text-slate-800">{details.branchName}</span>
              </div>
            )}
          </div>

          {/* Account Mode Toggle */}
          <div className="flex border-b border-slate-200 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setHasExistingAccount(false)}
              className={`pb-2.5 px-3 transition-colors ${
                !hasExistingAccount
                  ? 'border-b-2 border-teal-600 text-teal-600'
                  : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Set Up New Password
            </button>
            <button
              type="button"
              onClick={() => setHasExistingAccount(true)}
              className={`pb-2.5 px-3 transition-colors ${
                hasExistingAccount
                  ? 'border-b-2 border-teal-600 text-teal-600'
                  : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Accept with Existing Account
            </button>
          </div>

          {!hasExistingAccount ? (
            <form onSubmit={handlePasswordSetup} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Create Password *
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    minLength={8}
                    maxLength={128}
                    placeholder="Minimum 8 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full pl-9 pr-3.5 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1">
                  Confirm Password *
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    minLength={8}
                    maxLength={128}
                    placeholder="Repeat password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    className="w-full pl-9 pr-3.5 py-2 border border-slate-300 rounded-lg text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
              </div>

              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200 text-[11px] text-slate-500 space-y-0.5">
                <p className="font-semibold text-slate-700">Security Requirements:</p>
                <p>• Minimum 8 characters long</p>
                <p>• Stored with Argon2id cryptographic hashing</p>
                <p>• Verifies your primary email identifier atomically</p>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-2.5 px-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm shadow-sm transition-colors flex items-center justify-center space-x-2"
              >
                <span>{submitting ? 'Setting Password...' : 'Initialize Password & Accept Role'}</span>
              </button>
            </form>
          ) : (
            <div className="space-y-4 text-center">
              <p className="text-xs text-slate-600 leading-relaxed">
                If you already hold an active UniteCare account registered to{' '}
                <span className="font-semibold text-slate-800">{details?.recipientEmail}</span>,
                you can claim your administrative role directly.
              </p>

              <button
                type="button"
                onClick={handleAcceptExisting}
                disabled={submitting || declining}
                className="w-full py-2.5 px-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm shadow-sm transition-colors flex items-center justify-center space-x-2"
              >
                <span>{submitting ? 'Verifying & Claiming...' : 'Claim Role with Existing Account'}</span>
              </button>
            </div>
          )}

          <div className="pt-3 border-t border-slate-100 text-center">
            <button
              type="button"
              onClick={handleDeclineInvitation}
              disabled={submitting || declining}
              className="text-xs font-semibold text-rose-600 hover:text-rose-700 hover:underline disabled:opacity-50"
            >
              {declining ? 'Declining Invitation...' : 'Decline / Reject Invitation'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function InvitationAcceptPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
          <p className="text-sm text-slate-500">Loading...</p>
        </div>
      }
    >
      <InvitationAcceptContent />
    </Suspense>
  );
}

