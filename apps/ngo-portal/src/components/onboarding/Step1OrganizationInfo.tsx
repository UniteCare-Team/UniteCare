'use client';

import React from 'react';
import { Building2, Info, FileCheck2, Calendar, Hash } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

export interface Step1Data {
  legalName: string;
  displayName: string;
  ngoCategory: string;
  registrationNumber: string;
  registrationDate: string;
}

interface Step1OrganizationInfoProps {
  data: Step1Data;
  onChange: (field: keyof Step1Data, value: string) => void;
  errors: Partial<Record<keyof Step1Data, string>>;
}

export function Step1OrganizationInfo({
  data,
  onChange,
  errors,
}: Step1OrganizationInfoProps) {
  const { t: rawT } = useLanguage();
  const t = rawT as any;

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Step Header */}
      <div className="border-b border-slate-200 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
            <Building2 className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {t.step1_title || 'Organization Information'}
            </h2>
            <p className="text-xs text-slate-500">
              {t.step1_desc || 'Legal identity and statutory registration credentials.'}
            </p>
          </div>
        </div>
      </div>

      {/* Info Notice */}
      <div className="p-3.5 bg-sky-50/70 border border-sky-200/80 rounded-xl flex items-start gap-3 text-xs text-sky-900 leading-relaxed">
        <Info className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-sky-950">Statutory Compliance Note:</span> Ensure all entered legal details exactly match your certified Registration Certificate or Deed. Discrepancies between entered names and compliance documents will stall platform verification.
        </div>
      </div>

      {/* Form Fields */}
      <div className="space-y-5">
        {/* Legal Name */}
        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.legal_name || 'Legal Entity Name'} <span className="text-rose-500">*</span>
          </label>
          <div className="relative">
            <input
              type="text"
              value={data.legalName}
              onChange={(e) => onChange('legalName', e.target.value)}
              placeholder="e.g. Kolkata Humanitarian Relief Society"
              className={`w-full px-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                errors.legalName
                  ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                  : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
              }`}
            />
          </div>
          {errors.legalName ? (
            <p className="mt-1 text-xs text-rose-600 font-medium">{errors.legalName}</p>
          ) : (
            <p className="mt-1 text-[11px] text-slate-500">
              {t.legal_name_helper || 'Official name registered with the statutory authorities.'}
            </p>
          )}
        </div>

        {/* Display / Public Name */}
        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.display_name || 'Public / Operating Moniker'} <span className="text-rose-500">*</span>
          </label>
          <input
            type="text"
            value={data.displayName}
            onChange={(e) => onChange('displayName', e.target.value)}
            placeholder="e.g. Kolkata Relief Hub"
            className={`w-full px-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
              errors.displayName
                ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
            }`}
          />
          {errors.displayName ? (
            <p className="mt-1 text-xs text-rose-600 font-medium">{errors.displayName}</p>
          ) : (
            <p className="mt-1 text-[11px] text-slate-500">
              {t.display_name_helper || 'Short, recognizable name used across platform relief directories.'}
            </p>
          )}
        </div>

        {/* NGO Category */}
        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.ngo_category || 'Statutory Entity Category'} <span className="text-rose-500">*</span>
          </label>
          <select
            value={data.ngoCategory}
            onChange={(e) => onChange('ngoCategory', e.target.value)}
            className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
          >
            <option value="society">Society (West Bengal Societies Registration Act / Societies Act 1860)</option>
            <option value="trust">Public Charitable Trust (Indian Trusts Act)</option>
            <option value="section_8">Section 8 Non-Profit Company (Companies Act, 2013)</option>
            <option value="cooperative">Cooperative Society</option>
            <option value="other">Other Certified Non-Profit Entity</option>
          </select>
          <p className="mt-1 text-[11px] text-slate-500">
            {t.ngo_category_helper || 'Select the constitutional structure under which your NGO was incorporated.'}
          </p>
        </div>

        {/* Registration Number & Date */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.registration_number || 'Registration / Certificate No.'} <span className="text-rose-500">*</span>
            </label>
            <div className="relative">
              <Hash className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
              <input
                type="text"
                value={data.registrationNumber}
                onChange={(e) => onChange('registrationNumber', e.target.value)}
                placeholder="e.g. S/2L/12345 of 2021"
                className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                  errors.registrationNumber
                    ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                    : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
                }`}
              />
            </div>
            {errors.registrationNumber ? (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.registrationNumber}</p>
            ) : (
              <p className="mt-1 text-[11px] text-slate-500">
                {t.registration_number_helper || 'Official certificate registration number.'}
              </p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.registration_date || 'Date of Incorporation'}
            </label>
            <div className="relative">
              <Calendar className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
              <input
                type="date"
                value={data.registrationDate}
                onChange={(e) => onChange('registrationDate', e.target.value)}
                className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
              />
            </div>
            <p className="mt-1 text-[11px] text-slate-500">
              {t.registration_date_helper || 'Date shown on the official registration certificate.'}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
