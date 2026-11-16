'use client';

import React from 'react';
import { MapPin, Mail, Phone, Globe, Building } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

export interface Step2Data {
  officialEmail: string;
  officialPhone: string;
  websiteUrl: string;
  addressLine1: string;
  addressLine2: string;
  city: string;
  district: string;
  state: string;
  postalCode: string;
  country: string;
}

interface Step2AddressContactProps {
  data: Step2Data;
  onChange: (field: keyof Step2Data, value: string) => void;
  errors: Partial<Record<keyof Step2Data, string>>;
}

const WEST_BENGAL_DISTRICTS = [
  'Kolkata',
  'Howrah',
  'North 24 Parganas',
  'South 24 Parganas',
  'Hooghly',
  'Nadia',
  'Purba Medinipur',
  'Paschim Medinipur',
  'Murshidabad',
  'Malda',
  'Darjeeling',
  'Jalpaiguri',
  'Bankura',
  'Purulia',
  'Birbhum',
  'Alipurduar',
  'Cooch Behar',
  'Dakshin Dinajpur',
  'Uttar Dinajpur',
  'Jhargram',
  'Kalimpong',
  'Paschim Bardhaman',
  'Purba Bardhaman',
];

export function Step2AddressContact({
  data,
  onChange,
  errors,
}: Step2AddressContactProps) {
  const { t: rawT } = useLanguage();
  const t = rawT as any;

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="border-b border-slate-200 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
            <MapPin className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {t.step2_title || 'Registered Address & Official Contact'}
            </h2>
            <p className="text-xs text-slate-500">
              {t.step2_desc || 'Statutory registered office and primary communications channels.'}
            </p>
          </div>
        </div>
      </div>

      {/* Communications Channels */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.official_email || 'Official Organization Email'} <span className="text-rose-500">*</span>
          </label>
          <div className="relative">
            <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
            <input
              type="email"
              value={data.officialEmail}
              onChange={(e) => onChange('officialEmail', e.target.value)}
              placeholder="contact@kolkatarelief.org"
              className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                errors.officialEmail
                  ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                  : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
              }`}
            />
          </div>
          {errors.officialEmail ? (
            <p className="mt-1 text-xs text-rose-600 font-medium">{errors.officialEmail}</p>
          ) : (
            <p className="mt-1 text-[11px] text-slate-500">
              {t.official_email_helper || 'Used for official statutory and audit correspondence.'}
            </p>
          )}
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.official_phone || 'Official Contact Telephone'} <span className="text-rose-500">*</span>
          </label>
          <div className="relative">
            <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
            <input
              type="tel"
              value={data.officialPhone}
              onChange={(e) => onChange('officialPhone', e.target.value)}
              placeholder="+91 98300 00000"
              className={`w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                errors.officialPhone
                  ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                  : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
              }`}
            />
          </div>
          {errors.officialPhone ? (
            <p className="mt-1 text-xs text-rose-600 font-medium">{errors.officialPhone}</p>
          ) : (
            <p className="mt-1 text-[11px] text-slate-500">
              {t.official_phone_helper || 'Landline or primary NGO helpline with +91 country code.'}
            </p>
          )}
        </div>
      </div>

      {/* Website */}
      <div>
        <label className="block text-xs font-semibold text-slate-800 mb-1">
          {t.website_url || 'Official Website / Web Presence'}
        </label>
        <div className="relative">
          <Globe className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
          <input
            type="url"
            value={data.websiteUrl}
            onChange={(e) => onChange('websiteUrl', e.target.value)}
            placeholder="https://www.kolkatarelief.org"
            className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
          />
        </div>
        <p className="mt-1 text-[11px] text-slate-500">
          {t.website_url_helper || 'Public portal or organizational transparency webpage.'}
        </p>
      </div>

      {/* Registered Office Address */}
      <div className="pt-2 border-t border-slate-200/80 space-y-4">
        <div className="flex items-center gap-2">
          <Building className="w-4 h-4 text-teal-600" />
          <h3 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
            Registered Office Physical Address
          </h3>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.address_line1 || 'Address Line 1'} <span className="text-rose-500">*</span>
          </label>
          <input
            type="text"
            value={data.addressLine1}
            onChange={(e) => onChange('addressLine1', e.target.value)}
            placeholder="Premises No., Building Name, Street / Road"
            className={`w-full px-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
              errors.addressLine1
                ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
            }`}
          />
          {errors.addressLine1 && (
            <p className="mt-1 text-xs text-rose-600 font-medium">{errors.addressLine1}</p>
          )}
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-800 mb-1">
            {t.address_line2 || 'Address Line 2 (Optional)'}
          </label>
          <input
            type="text"
            value={data.addressLine2}
            onChange={(e) => onChange('addressLine2', e.target.value)}
            placeholder="Locality, Landmark, Floor / Suite"
            className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.city || 'City / Town'} <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={data.city}
              onChange={(e) => onChange('city', e.target.value)}
              placeholder="e.g. Kolkata"
              className={`w-full px-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                errors.city
                  ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                  : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
              }`}
            />
            {errors.city && (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.city}</p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.district || 'District'} <span className="text-rose-500">*</span>
            </label>
            <select
              value={data.district}
              onChange={(e) => onChange('district', e.target.value)}
              className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
            >
              {WEST_BENGAL_DISTRICTS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.state || 'State / UT'} <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={data.state}
              onChange={(e) => onChange('state', e.target.value)}
              className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.postal_code || 'Postal PIN Code'} <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              maxLength={6}
              value={data.postalCode}
              onChange={(e) => onChange('postalCode', e.target.value.replace(/\D/g, ''))}
              placeholder="700001"
              className={`w-full px-3.5 py-2.5 text-sm bg-white border rounded-lg transition-colors focus:outline-none focus:ring-2 ${
                errors.postalCode
                  ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-200 text-rose-900'
                  : 'border-slate-300 focus:border-teal-500 focus:ring-teal-500/20 text-slate-900'
              }`}
            />
            {errors.postalCode && (
              <p className="mt-1 text-xs text-rose-600 font-medium">{errors.postalCode}</p>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              {t.country || 'Country'} <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={data.country}
              disabled
              className="w-full px-3.5 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-600 cursor-not-allowed"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
