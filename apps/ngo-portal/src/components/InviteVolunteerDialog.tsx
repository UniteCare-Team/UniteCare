'use client';

import React, { useState } from 'react';
import type { Branch, VolunteerInvitationDTO } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

export interface InviteVolunteerDialogProps {
  organizationId: string;
  branches: Branch[];
  isOpen: boolean;
  onClose: () => void;
  onInvited: (invitation: VolunteerInvitationDTO) => void;
}

const COUNTRY_CODES = [
  { code: '+91', label: 'India (+91)' },
  { code: '+880', label: 'Bangladesh (+880)' },
  { code: '+977', label: 'Nepal (+977)' },
  { code: '+1', label: 'US (+1)' },
  { code: '+44', label: 'UK (+44)' },
];

export function InviteVolunteerDialog({
  organizationId,
  branches,
  isOpen,
  onClose,
  onInvited,
}: InviteVolunteerDialogProps) {
  const [countryCode, setCountryCode] = useState('+91');
  const [phoneInput, setPhoneInput] = useState('');
  const [inviteeName, setInviteeName] = useState('');
  const [inviteeEmail, setInviteeEmail] = useState('');
  const [branchId, setBranchId] = useState('');
  const [intendedRole, setIntendedRole] = useState('volunteer');
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdInvite, setCreatedInvite] = useState<VolunteerInvitationDTO | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const digits = phoneInput.replace(/\D/g, '').replace(/^0+/, '');
    if (digits.length < 7) {
      setError('Please enter a valid mobile number.');
      return;
    }
    const e164 = phoneInput.trim().startsWith('+')
      ? phoneInput.trim().replace(/[\s\-()]/g, '')
      : `${countryCode}${digits}`;

    setSubmitting(true);
    try {
      const inv = await apiClient.members.createVolunteerInvitation(organizationId, {
        phone: e164,
        email: inviteeEmail.trim() || null,
        invitee_name: inviteeName.trim() || null,
        branch_id: branchId || null,
        intended_role: intendedRole,
        message: message.trim() || null,
      });
      setCreatedInvite(inv);
      onInvited(inv);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to create volunteer invitation.');
    } finally {
      setSubmitting(false);
    }
  };

  const resetAndClose = () => {
    setPhoneInput('');
    setInviteeName('');
    setInviteeEmail('');
    setBranchId('');
    setMessage('');
    setError(null);
    setCreatedInvite(null);
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Invite Volunteer"
    >
      <div className="bg-white rounded-xl shadow-xl border border-slate-200 max-w-md w-full p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-slate-900">Add / Invite Volunteer</h2>
          <button
            type="button"
            onClick={resetAndClose}
            className="text-slate-400 hover:text-slate-700 text-sm"
          >
            ✕
          </button>
        </div>

        {createdInvite ? (
          <div className="space-y-4">
            <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-200 space-y-2">
              <div className="text-sm font-semibold text-emerald-900">
                Volunteer Invitation Created
              </div>
              <p className="text-xs text-emerald-800">
                {createdInvite.is_existing_user
                  ? 'Existing UniteCare account detected — linked without creating a duplicate identity.'
                  : 'New volunteer invitation generated. Share the invite code or wait for SMS delivery.'}
              </p>
              <div className="flex items-center justify-between bg-white px-3 py-2 rounded border border-emerald-200">
                <span className="text-xs text-slate-500">Invite Code</span>
                <span className="font-mono font-bold text-slate-900">
                  {createdInvite.invite_code}
                </span>
              </div>
              <div className="text-xs text-slate-600">
                Phone: {createdInvite.invitee_phone} · Delivery: {createdInvite.delivery_status}
              </div>
            </div>
            <button
              type="button"
              onClick={resetAndClose}
              className="w-full py-2.5 rounded-lg bg-teal-600 text-white text-sm font-semibold hover:bg-teal-700"
            >
              Done
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Mobile Number *
              </label>
              <div className="flex gap-2">
                <select
                  value={countryCode}
                  onChange={(e) => setCountryCode(e.target.value)}
                  className="px-2.5 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                >
                  {COUNTRY_CODES.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <input
                  type="tel"
                  required
                  value={phoneInput}
                  onChange={(e) => setPhoneInput(e.target.value)}
                  placeholder="9876543210"
                  className="flex-1 px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Volunteer Name (Optional)
                </label>
                <input
                  type="text"
                  value={inviteeName}
                  onChange={(e) => setInviteeName(e.target.value)}
                  placeholder="Full name"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Email Address (Optional)
                </label>
                <input
                  type="email"
                  value={inviteeEmail}
                  onChange={(e) => setInviteeEmail(e.target.value)}
                  placeholder="volunteer@example.com"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Branch Association
              </label>
              <select
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="">Organization HQ / General</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.branch_code})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Role
              </label>
              <select
                value={intendedRole}
                onChange={(e) => setIntendedRole(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="volunteer">Volunteer</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Invitation Message (Optional)
              </label>
              <textarea
                rows={2}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Welcome to our field relief team..."
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>

            {error && (
              <div role="alert" className="p-2.5 text-xs text-red-700 bg-red-50 rounded-lg">
                {error}
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={resetAndClose}
                className="px-4 py-2 text-sm rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-4 py-2 text-sm rounded-lg bg-teal-600 text-white font-semibold hover:bg-teal-700 disabled:opacity-50"
              >
                {submitting ? 'Sending...' : 'Generate & Send Invite'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
