'use client';

import React, { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  Search,
  Clock,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Loader2,
  Send,
  XCircle,
  ShieldCheck,
} from 'lucide-react';
import type { VolunteerApplicationTrackResponse } from '@unitecare/api-client';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  DocumentUploadPreview,
  type LocalUploadedDocument,
} from '@/components/volunteers/DocumentUploadPreview';

const STATUS_STYLE: Record<string, string> = {
  draft: 'bg-slate-100 text-slate-700',
  submitted: 'bg-sky-100 text-sky-800',
  under_review: 'bg-amber-100 text-amber-800',
  additional_info_requested: 'bg-purple-100 text-purple-800',
  resubmitted: 'bg-indigo-100 text-indigo-800',
  approved: 'bg-emerald-100 text-emerald-800',
  rejected: 'bg-rose-100 text-rose-800',
  withdrawn: 'bg-slate-200 text-slate-600',
};

function VolunteerStatusContent() {
  const searchParams = useSearchParams();
  const [code, setCode] = useState(searchParams.get('code') || '');
  const [phone, setPhone] = useState(searchParams.get('phone') || '+91');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [result, setResult] = useState<VolunteerApplicationTrackResponse | null>(null);

  // Additional-info response state
  const [resubmitNote, setResubmitNote] = useState('');
  const [updatedAddress, setUpdatedAddress] = useState('');
  const [updatedAvailabilityNotes, setUpdatedAvailabilityNotes] = useState('');
  const [extraDoc, setExtraDoc] = useState<LocalUploadedDocument | null>(null);
  const [busyAction, setBusyAction] = useState(false);

  const performLookup = useCallback(async (refCode: string, phoneVal: string) => {
    if (!refCode.trim() || !phoneVal.trim()) return;
    setLoading(true);
    setError(null);
    setBanner(null);
    try {
      const data = await apiClient.volunteers.trackApplication({
        application_code: refCode.trim().toUpperCase(),
        primary_phone: phoneVal.replace(/[\s-]/g, ''),
      });
      setResult(data);
    } catch (err) {
      setResult(null);
      setError(
        getSafeUserErrorMessage(
          err,
          'No volunteer application matched that reference code and phone number.'
        )
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const c = searchParams.get('code');
    const p = searchParams.get('phone');
    if (c && p) {
      void performLookup(c, p);
    }
  }, [searchParams, performLookup]);

  const handleTrackSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void performLookup(code, phone);
  };

  const handleResubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!result || !result.tracking_token) return;
    setBusyAction(true);
    setError(null);
    setBanner(null);
    try {
      if (extraDoc) {
        await apiClient.volunteers.uploadDocument(
          result.id,
          {
            category: 'other',
            title: 'Requested Supporting Document',
            file_name: extraDoc.fileName,
            mime_type: extraDoc.mimeType,
            content_base64: extraDoc.base64Content,
          },
          result.tracking_token
        );
      }

      const patchPayload: Record<string, unknown> = {
        resubmit: true,
        resubmission_note: resubmitNote.trim() || 'Provided requested additional information.',
      };
      if (updatedAddress.trim().length >= 3) {
        patchPayload.address_line = updatedAddress.trim();
      }
      if (updatedAvailabilityNotes.trim()) {
        patchPayload.availability_notes = updatedAvailabilityNotes.trim();
      }

      await apiClient.volunteers.updateApplication(
        result.id,
        patchPayload,
        result.tracking_token
      );
      setBanner('Your updated details and documents have been resubmitted to the NGO for review.');
      setResubmitNote('');
      setUpdatedAddress('');
      setUpdatedAvailabilityNotes('');
      setExtraDoc(null);
      await performLookup(result.application_code, phone);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Failed to resubmit application.'));
    } finally {
      setBusyAction(false);
    }
  };

  const handleWithdraw = async () => {
    if (!result || !result.tracking_token) return;
    setBusyAction(true);
    setError(null);
    try {
      await apiClient.volunteers.withdrawApplication(
        result.id,
        'Withdrawn by applicant',
        result.tracking_token
      );
      setBanner('Your volunteer application has been withdrawn.');
      await performLookup(result.application_code, phone);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to withdraw application.'));
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto px-4 py-10 space-y-6">
      <div>
        <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-teal-700 bg-teal-50 border border-teal-200 px-3 py-1 rounded-full">
          Application Tracking
        </span>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-2">
          Track Your Volunteer Application
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Enter your reference code and registered mobile number to check review progress or respond to NGO information requests.
        </p>
      </div>

      {/* Lookup Form */}
      <form
        onSubmit={handleTrackSubmit}
        className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs grid grid-cols-1 sm:grid-cols-3 gap-3 items-end"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Application Code
          </label>
          <input
            type="text"
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="UC-VOL-XXXXXXXX"
            className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono uppercase"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Primary Phone (E.164)
          </label>
          <input
            type="tel"
            required
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+919876543210"
            className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-sm disabled:opacity-60"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
          Check Status
        </button>
      </form>

      {error && (
        <div role="alert" className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex gap-2 text-sm text-rose-800">
          <AlertCircle className="w-5 h-5 shrink-0 text-rose-600" />
          <span>{error}</span>
        </div>
      )}

      {banner && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4 flex gap-2 text-sm text-emerald-800">
          <CheckCircle2 className="w-5 h-5 shrink-0 text-emerald-600" />
          <span>{banner}</span>
        </div>
      )}

      {result && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-6 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <p className="text-xs font-mono text-slate-500">{result.application_code}</p>
              <h2 className="text-lg font-bold text-slate-900">{result.full_name}</h2>
              <p className="text-xs text-slate-600 mt-0.5">
                NGO: <strong>{result.organization_name}</strong>
                {result.branch_name ? ` • Branch: ${result.branch_name}` : ''}
              </p>
            </div>
            <span
              className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-bold uppercase ${
                STATUS_STYLE[result.status] || 'bg-slate-100 text-slate-700'
              }`}
            >
              {result.status.replace(/_/g, ' ')}
            </span>
          </div>

          <div className="p-6 space-y-5 text-sm">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                <span className="text-slate-500 block">Submitted</span>
                <strong className="text-slate-900">
                  {result.submitted_at ? new Date(result.submitted_at).toLocaleDateString() : 'Draft'}
                </strong>
              </div>
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                <span className="text-slate-500 block">Background Check</span>
                <strong className="text-slate-900 uppercase">
                  {result.background_check_status.replace(/_/g, ' ')}
                </strong>
              </div>
              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                <span className="text-slate-500 block">NGO Member ID</span>
                <strong className="text-teal-700 font-mono">
                  {result.member_code || 'Assigned upon approval'}
                </strong>
              </div>
            </div>

            {result.status === 'approved' && (
              <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4 flex items-start gap-3">
                <ShieldCheck className="w-5 h-5 text-emerald-700 shrink-0 mt-0.5" />
                <div className="text-xs text-emerald-950 space-y-1">
                  <p className="font-bold">Application Approved! Member ID: {result.member_code}</p>
                  <p>
                    Membership status: <strong className="uppercase">{result.membership_status?.replace(/_/g, ' ')}</strong>. Sign in to the UniteCare Android app using your registered mobile number and OTP to activate and access your volunteer workspace.
                  </p>
                </div>
              </div>
            )}

            {result.status === 'rejected' && result.rejection_reason && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-xs text-rose-900">
                <p className="font-bold">NGO Decision Reason:</p>
                <p className="mt-1">{result.rejection_reason}</p>
              </div>
            )}

            {/* Additional Info Requested — Inline Response & Resubmit */}
            {result.can_edit_and_resubmit && (
              <form
                onSubmit={handleResubmit}
                className="rounded-xl bg-purple-50 border border-purple-200 p-5 space-y-4"
              >
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="w-5 h-5 text-purple-700 shrink-0 mt-0.5" />
                  <div>
                    <h3 className="text-sm font-bold text-purple-950">
                      Additional Information Requested by NGO
                    </h3>
                    <p className="text-xs text-purple-900 mt-1">
                      {result.additional_info_request_reason ||
                        'Please update the requested information or upload supporting documents and resubmit.'}
                    </p>
                  </div>
                </div>

                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-800 mb-1">
                      Response / Clarification Note <span className="text-rose-600">*</span>
                    </label>
                    <textarea
                      required
                      rows={2}
                      value={resubmitNote}
                      onChange={(e) => setResubmitNote(e.target.value)}
                      placeholder="Explain the updates or documents you are providing..."
                      className="w-full rounded-xl border border-purple-300 bg-white px-3 py-2 text-xs"
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <input
                      type="text"
                      value={updatedAddress}
                      onChange={(e) => setUpdatedAddress(e.target.value)}
                      placeholder="Updated Address (optional)"
                      className="rounded-xl border border-purple-300 bg-white px-3 py-2 text-xs"
                    />
                    <input
                      type="text"
                      value={updatedAvailabilityNotes}
                      onChange={(e) => setUpdatedAvailabilityNotes(e.target.value)}
                      placeholder="Updated Availability Notes (optional)"
                      className="rounded-xl border border-purple-300 bg-white px-3 py-2 text-xs"
                    />
                  </div>
                  <DocumentUploadPreview
                    label="Upload Requested Supporting Document (Optional)"
                    value={extraDoc}
                    onChange={setExtraDoc}
                  />
                </div>

                <button
                  type="submit"
                  disabled={busyAction}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-purple-700 hover:bg-purple-600 text-white text-xs font-bold disabled:opacity-60"
                >
                  {busyAction ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  Update &amp; Resubmit Application
                </button>
              </form>
            )}

            {/* Review Timeline */}
            {result.events.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Application Timeline
                </h3>
                <ul className="space-y-2">
                  {result.events.map((ev) => (
                    <li
                      key={ev.id}
                      className="flex items-start gap-2.5 text-xs text-slate-700 border-l-2 border-teal-200 pl-3 py-1"
                    >
                      <Clock className="w-3.5 h-3.5 text-teal-600 shrink-0 mt-0.5" />
                      <div>
                        <span className="font-semibold capitalize">
                          {ev.event_type.replace(/_/g, ' ')}
                        </span>
                        {ev.reason && <p className="text-slate-600 mt-0.5">{ev.reason}</p>}
                        <span className="text-[11px] text-slate-400">
                          {new Date(ev.created_at).toLocaleString()}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {result.can_withdraw && (
              <div className="pt-3 border-t border-slate-100 flex justify-end">
                <button
                  type="button"
                  disabled={busyAction}
                  onClick={() => void handleWithdraw()}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-semibold"
                >
                  <XCircle className="w-4 h-4" />
                  Withdraw Application
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="text-center text-xs text-slate-500">
        Need to start a new volunteer application?{' '}
        <Link href="/volunteer/apply" className="text-teal-700 font-semibold hover:underline">
          Apply as Volunteer
        </Link>
      </div>
    </div>
  );
}

export default function VolunteerStatusPage() {
  return (
    <Suspense
      fallback={
        <div className="py-16 text-center text-sm text-slate-500">Loading tracker...</div>
      }
    >
      <VolunteerStatusContent />
    </Suspense>
  );
}
