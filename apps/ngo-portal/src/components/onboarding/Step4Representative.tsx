'use client';

import React from 'react';
import { UserCheck, ShieldAlert, Mail, Phone, User, Award, Lock, KeyRound } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

export interface Step4Data {
  representativeName: string;
  representativeDesignation: string;
  representativeEmail: string;
  representativePhone: string;
  password?: string;
  confirmPassword?: string;
}

interface Step4RepresentativeProps {
  data: Step4Data;
  onChange: (field: keyof Step4Data, value: string) => void;
  errors: Partial<Record<keyof Step4Data, string>>;
  requirePassword?: boolean;
}

const COMMON_DESIGNATIONS = [
  'Secretary / General Secretary',
  'President',
  'Managing Trustee',
  'Executive Director',
  'Director / Principal Officer',
  'Treasurer',
  'Authorized Signatory',
];

export function Step4Representative({
  data,
  onChange,
  errors,
  requirePassword = false,
}: Step4RepresentativeProps) {
  const { t: rawT } = useLanguage();
  const t = rawT as any;

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="border-b border-slate-200 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
            <UserCheck className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {t.step4_title || 'Initial Administrator & Primary Representative'}
            </h2>
            <p className="text-xs text-slate-500">
              {t.step4_desc || 'Personal identity and login credentials for the initial NGO administrator.'}
            </p>
          </div>
        </div>
      </div>

      {/* Statutory Accountability Notice */}
      <div className="p-4 bg-amber-50/70 border border-amber-200/80 rounded-xl flex items-start gap-3 text-xs text-amber-900 leading-relaxed">
        <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-amber-950">Statutory Fiduciary Designation:</span> The individual designated here must be an authorized governing board member or executive officer holding legal authority to bind the NGO. Upon verification and approval by the platform board, this individual will be issued the primary root ownership credentials for the organization.
        </div>
      </div>

      {/* Form Fields */}
      <div className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.representative_name || 'Initial Administrator Full Name'} <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <User className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
              <input
                type="text"
                value={data.representativeName}
                onChange={(e) => onChange('representativeName', e.target.value)}
                placeholder="e.g. Dr. Anirban Roy"
                className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                  errors.representativeName
                    ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                    : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                }`}
              />
            </div>
            {errors.representativeName ? (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.representativeName}</p>
            ) : (
              <p className="mt-1 text-[11px] text-slate-500">
                {t.representative_name_helper || 'Full legal name as printed on government photo ID.'}
              </p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.representative_designation || 'Statutory Designation / Position'} <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <Award className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
              <input
                type="text"
                list="designations-list"
                value={data.representativeDesignation}
                onChange={(e) => onChange('representativeDesignation', e.target.value)}
                placeholder="e.g. General Secretary"
                className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                  errors.representativeDesignation
                    ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                    : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                }`}
              />
              <datalist id="designations-list">
                {COMMON_DESIGNATIONS.map((desig) => (
                  <option key={desig} value={desig} />
                ))}
              </datalist>
            </div>
            {errors.representativeDesignation ? (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.representativeDesignation}</p>
            ) : (
              <p className="mt-1 text-[11px] text-slate-500">
                {t.representative_designation_helper || 'Official statutory position (e.g., Secretary, President, Managing Trustee).'}
              </p>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.representative_email || 'Direct Email Address'} <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
              <input
                type="email"
                value={data.representativeEmail}
                onChange={(e) => onChange('representativeEmail', e.target.value)}
                placeholder="anirban.roy@kolkatarelief.org"
                className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                  errors.representativeEmail
                    ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                    : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                }`}
              />
            </div>
            {errors.representativeEmail ? (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.representativeEmail}</p>
            ) : (
              <p className="mt-1 text-[11px] text-slate-500">
                {t.representative_email_helper || 'Personal official inbox for ownership delegation credentials.'}
              </p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.representative_phone || 'Direct Mobile Telephone'} <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
              <input
                type="tel"
                value={data.representativePhone}
                onChange={(e) => onChange('representativePhone', e.target.value)}
                placeholder="+91 98300 12345"
                className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                  errors.representativePhone
                    ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                    : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                }`}
              />
            </div>
            {errors.representativePhone ? (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.representativePhone}</p>
            ) : (
              <p className="mt-1 text-[11px] text-slate-500">
                {t.representative_phone_helper || 'Active direct mobile number for emergency verification contact.'}
              </p>
            )}
          </div>
        </div>

        {requirePassword && (
          <div className="pt-3 border-t border-slate-200">
            <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider mb-3">
              Initial Administrator Login Credentials
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">
                  Create Password <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                  <input
                    type="password"
                    minLength={8}
                    maxLength={128}
                    value={data.password || ''}
                    onChange={(e) => onChange('password', e.target.value)}
                    placeholder="Minimum 8 characters"
                    className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                      errors.password
                        ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                        : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                    }`}
                  />
                </div>
                {errors.password ? (
                  <p className="mt-1 text-xs text-rose-600 font-medium">{errors.password}</p>
                ) : (
                  <p className="mt-1 text-[11px] text-slate-500">
                    Minimum 8 characters. Used to sign in immediately with the direct email above.
                  </p>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">
                  Confirm Password <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                  <input
                    type="password"
                    minLength={8}
                    maxLength={128}
                    value={data.confirmPassword || ''}
                    onChange={(e) => onChange('confirmPassword', e.target.value)}
                    placeholder="Re-enter password"
                    className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                      errors.confirmPassword
                        ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                        : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                    }`}
                  />
                </div>
                {errors.confirmPassword && (
                  <p className="mt-1 text-xs text-rose-600 font-medium">{errors.confirmPassword}</p>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
