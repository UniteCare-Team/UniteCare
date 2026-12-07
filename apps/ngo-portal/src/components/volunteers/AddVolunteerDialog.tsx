'use client';

import React, { useState } from 'react';
import type { Branch, DirectRegisterVolunteerResponse } from '@unitecare/api-client';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

export interface AddVolunteerDialogProps {
  organizationId: string;
  branches: Branch[];
  isOpen: boolean;
  onClose: () => void;
  onRegistered: (result: DirectRegisterVolunteerResponse) => void;
}

const COUNTRY_CODES = [
  { code: '+91', label: 'India (+91)' },
  { code: '+880', label: 'Bangladesh (+880)' },
  { code: '+977', label: 'Nepal (+977)' },
  { code: '+1', label: 'US (+1)' },
  { code: '+44', label: 'UK (+44)' },
];

export function AddVolunteerDialog({
  organizationId,
  branches,
  isOpen,
  onClose,
  onRegistered,
}: AddVolunteerDialogProps) {
  const [fullName, setFullName] = useState('');
  const [countryCode, setCountryCode] = useState('+91');
  const [phoneInput, setPhoneInput] = useState('');
  const [email, setEmail] = useState('');
  const [branchId, setBranchId] = useState('');
  const [skillsInput, setSkillsInput] = useState('');
  const [availability, setAvailability] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('West Bengal');
  const [emergencyName, setEmergencyName] = useState('');
  const [emergencyPhone, setEmergencyPhone] = useState('');
  const [notes, setNotes] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DirectRegisterVolunteerResponse | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (fullName.trim().length < 2) {
      setError('Please enter the volunteer full name.');
      return;
    }
    const digits = phoneInput.replace(/\D/g, '').replace(/^0+/, '');
    if (digits.length < 7) {
      setError('Please enter a valid mobile number.');
      return;
    }
    const e164 = phoneInput.trim().startsWith('+')
      ? phoneInput.trim().replace(/[\s\-()]/g, '')
      : `${countryCode}${digits}`;

    const cleanEmergencyPhone = emergencyPhone.trim()
      ? emergencyPhone.trim().startsWith('+')
        ? emergencyPhone.trim().replace(/[\s\-()]/g, '')
        : `${countryCode}${emergencyPhone.replace(/\D/g, '').replace(/^0+/, '')}`
      : null;

    setSubmitting(true);
    try {
      const res = await apiClient.volunteers.directRegister(organizationId, {
        full_name: fullName.trim(),
        phone: e164,
        email: email.trim() || null,
        branch_id: branchId || null,
        skills: skillsInput
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        availability: availability.trim() || null,
        location_city: city.trim() || null,
        location_state: stateName.trim() || 'West Bengal',
        emergency_contact_name: emergencyName.trim() || null,
        emergency_contact_phone: cleanEmergencyPhone,
        notes: notes.trim() || null,
      });
      setResult(res);
      onRegistered(res);
    } catch (err: unknown) {
      setError(getSafeUserErrorMessage(err, 'Failed to register volunteer directly.'));
    } finally {
      setSubmitting(false);
    }
  };

  const resetAndClose = () => {
    setFullName('');
    setPhoneInput('');
    setEmail('');
    setBranchId('');
    setSkillsInput('');
    setAvailability('');
    setCity('');
    setEmergencyName('');
    setEmergencyPhone('');
    setNotes('');
    setError(null);
    setResult(null);
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-label="Add Volunteer"
    >
      <div className="bg-white rounded-2xl shadow-xl border border-slate-200 max-w-lg w-full p-6 space-y-4 my-8">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">Add Volunteer (Direct Registration)</h2>
            <p className="text-xs text-slate-500">
              No password is created. Existing UniteCare accounts are automatically reused by mobile number.
            </p>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            className="text-slate-400 hover:text-slate-700 text-sm p-1"
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        {result ? (
          <div className="space-y-4">
            <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 space-y-2.5 text-xs">
              <p className="text-sm font-bold text-emerald-900">Volunteer Registered</p>
              <p className="text-emerald-800">{result.message}</p>
              <div className="bg-white rounded-lg border border-emerald-200 p-3 space-y-1">
                <div className="flex justify-between">
                  <span className="text-slate-500">NGO Member ID</span>
                  <span className="font-mono font-bold text-teal-700">{result.member_code}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Status</span>
                  <span className="font-semibold capitalize">
                    {result.status.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Identity</span>
                  <span>
                    {result.existing_account_reused
                      ? 'Reused existing UniteCare account'
                      : 'Created new canonical identity'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Phone Verified</span>
                  <span>{result.phone_verified ? 'Yes (Active)' : 'Pending OTP Login'}</span>
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={resetAndClose}
              className="w-full py-2.5 rounded-xl bg-teal-600 text-white text-sm font-semibold hover:bg-teal-700"
            >
              Done
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3.5 text-sm">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Full Legal Name *
              </label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Volunteer full name"
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Mobile Number (Used for Android OTP Login) *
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
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Email (Optional)
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="volunteer@example.com"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Branch Assignment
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
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Skills (comma-separated)
                </label>
                <input
                  type="text"
                  value={skillsInput}
                  onChange={(e) => setSkillsInput(e.target.value)}
                  placeholder="First aid, Logistics"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Availability
                </label>
                <input
                  type="text"
                  value={availability}
                  onChange={(e) => setAvailability(e.target.value)}
                  placeholder="Weekends, Evenings"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  City / Locality
                </label>
                <input
                  type="text"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="Kolkata"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">State</label>
                <input
                  type="text"
                  value={stateName}
                  onChange={(e) => setStateName(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Emergency Contact Name
                </label>
                <input
                  type="text"
                  value={emergencyName}
                  onChange={(e) => setEmergencyName(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Emergency Contact Phone
                </label>
                <input
                  type="tel"
                  value={emergencyPhone}
                  onChange={(e) => setEmergencyPhone(e.target.value)}
                  placeholder="9876543211"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Registration Notes (Optional)
              </label>
              <input
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Onboarded during Kolkata relief camp"
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>

            {error && (
              <div role="alert" className="p-2.5 text-xs text-rose-700 bg-rose-50 rounded-lg">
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
                className="px-4 py-2 text-sm rounded-lg bg-emerald-600 text-white font-semibold hover:bg-emerald-700 disabled:opacity-50"
              >
                {submitting ? 'Registering...' : 'Register Volunteer'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
