'use client';

import React, { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  KeyRound,
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Smartphone,
  ArrowRight,
} from 'lucide-react';
import type {
  VolunteerInvitationAcceptResponse,
  VolunteerInvitationPublicLookupDTO,
} from '@unitecare/api-client';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

function VolunteerInviteContent() {
  const searchParams = useSearchParams();
  const [inviteCode, setInviteCode] = useState(searchParams.get('code') || '');
  const [lookup, setLookup] = useState<VolunteerInvitationPublicLookupDTO | null>(null);
  const [loadingLookup, setLoadingLookup] = useState(false);

  const [phone, setPhone] = useState('+91');
  const [fullName, setFullName] = useState('');
  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [accepted, setAccepted] = useState<VolunteerInvitationAcceptResponse | null>(null);

  const performLookup = useCallback(async (codeVal: string) => {
    const cleaned = codeVal.trim().toUpperCase();
    if (!cleaned) return;
    setLoadingLookup(true);
    setError(null);
    try {
      const data = await apiClient.volunteers.lookupInvitation(cleaned);
      setLookup(data);
      if (data.invitee_name) setFullName(data.invitee_name);
    } catch (err) {
      setLookup(null);
      setError(getSafeUserErrorMessage(err, 'Invalid or expired volunteer invitation code.'));
    } finally {
      setLoadingLookup(false);
    }
  }, []);

  useEffect(() => {
    const c = searchParams.get('code');
    if (c) void performLookup(c);
  }, [searchParams, performLookup]);

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const normalized = phone.replace(/[\s-]/g, '');
      const res = await apiClient.auth.requestOtp({
        phone: normalized,
        purpose: lookup?.is_existing_user ? 'login' : 'registration',
      });
      if (!res.challenge_id) {
        throw new Error('Could not send OTP to this phone number.');
      }
      setChallengeId(res.challenge_id);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to send OTP verification code.'));
    } finally {
      setBusy(false);
    }
  };

  const handleAccept = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lookup || !challengeId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.volunteers.acceptInvitation({
        invite_code: lookup.invite_code,
        challenge_id: challengeId,
        otp_code: otpCode.trim(),
        full_name: fullName.trim() || undefined,
      });
      setAccepted(res);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Failed to accept volunteer invitation.'));
    } finally {
      setBusy(false);
    }
  };

  if (accepted) {
    return (
      <div className="max-w-xl mx-auto px-4 py-12">
        <div className="bg-white rounded-2xl border border-emerald-200 shadow-lg p-6 sm:p-8 text-center space-y-4">
          <div className="w-14 h-14 rounded-2xl bg-emerald-100 text-emerald-700 flex items-center justify-center mx-auto">
            <CheckCircle2 className="w-8 h-8" />
          </div>
          <h1 className="text-2xl font-extrabold text-slate-900">Invitation Accepted!</h1>
          <p className="text-sm text-slate-600">{accepted.message}</p>
          <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs text-left space-y-1">
            <p>
              <strong>NGO:</strong> {accepted.organization_name}
            </p>
            {accepted.branch_name && (
              <p>
                <strong>Branch:</strong> {accepted.branch_name}
              </p>
            )}
            <p>
              <strong>Member ID:</strong>{' '}
              <span className="font-mono text-teal-700 font-bold">{accepted.member_code}</span>
            </p>
            <p>
              <strong>Status:</strong>{' '}
              <span className="uppercase font-semibold">{accepted.status.replace(/_/g, ' ')}</span>
            </p>
          </div>
          <div className="pt-2 flex flex-col sm:flex-row gap-3 justify-center">
            <Link
              href="/download"
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-sm"
            >
              Get UniteCare Android App
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/"
              className="inline-flex items-center justify-center px-5 py-2.5 rounded-xl border border-slate-300 text-slate-700 font-semibold text-sm"
            >
              Return Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-xl mx-auto px-4 py-10 space-y-6">
      <div>
        <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
          Volunteer Invitation
        </span>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-2">
          Accept Volunteer Invitation
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Enter the invitation code sent by your NGO and verify your mobile number via OTP.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex gap-2 text-sm text-rose-800">
          <AlertCircle className="w-5 h-5 shrink-0 text-rose-600" />
          <span>{error}</span>
        </div>
      )}

      {/* Step 1: Lookup code */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void performLookup(inviteCode);
        }}
        className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs flex flex-col sm:flex-row gap-3"
      >
        <input
          type="text"
          required
          value={inviteCode}
          onChange={(e) => setInviteCode(e.target.value)}
          placeholder="UC-INV-XXXXXXXX"
          className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm font-mono uppercase"
        />
        <button
          type="submit"
          disabled={loadingLookup}
          className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-sm disabled:opacity-60"
        >
          {loadingLookup ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}
          Verify Code
        </button>
      </form>

      {/* Step 2: OTP Verification & Accept */}
      {lookup && (
        <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-slate-900">{lookup.organization_name}</h2>
              {lookup.branch_name && (
                <p className="text-xs text-slate-600">Branch: {lookup.branch_name}</p>
              )}
              <p className="text-xs text-slate-500 mt-1">
                Invited mobile: <strong className="font-mono">{lookup.invitee_phone_masked}</strong> • Expires{' '}
                {new Date(lookup.expires_at).toLocaleDateString()}
              </p>
            </div>
            <span
              className={`px-2.5 py-1 rounded-full text-xs font-bold uppercase ${
                lookup.is_valid
                  ? 'bg-emerald-100 text-emerald-800'
                  : 'bg-rose-100 text-rose-800'
              }`}
            >
              {lookup.status}
            </span>
          </div>

          {!lookup.is_valid ? (
            <p className="text-sm text-rose-700">
              {lookup.message || 'This invitation is no longer valid.'}
            </p>
          ) : !challengeId ? (
            <form onSubmit={handleRequestOtp} className="space-y-4">
              {!lookup.is_existing_user && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Your Full Legal Name
                  </label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Enter your full name"
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                  />
                </div>
              )}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Confirm Invited Mobile Number (E.164)
                </label>
                <input
                  type="tel"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+919876543210"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                disabled={busy}
                className="w-full inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-sm disabled:opacity-60"
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Smartphone className="w-4 h-4" />}
                Send Verification OTP
              </button>
            </form>
          ) : (
            <form onSubmit={handleAccept} className="space-y-4">
              <div className="rounded-xl bg-teal-50 border border-teal-200 p-3 text-xs text-teal-900">
                Enter the 6-digit verification code sent to <strong>{phone}</strong>.
              </div>
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                required
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                placeholder="6-digit OTP"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-center text-lg font-mono tracking-widest"
              />
              <button
                type="submit"
                disabled={busy || otpCode.length !== 6}
                className="w-full inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-sm disabled:opacity-60"
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <ShieldCheck className="w-4 h-4" />}
                Verify OTP &amp; Accept Invitation
              </button>
            </form>
          )}
        </div>
      )}
    </div>
  );
}

export default function VolunteerInvitePage() {
  return (
    <Suspense fallback={<div className="py-16 text-center text-sm text-slate-500">Loading...</div>}>
      <VolunteerInviteContent />
    </Suspense>
  );
}
