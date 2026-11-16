'use client';

import React, { useState } from 'react';
import {
  SendHorizontal,
  Edit3,
  CheckCircle2,
  AlertCircle,
  Building2,
  MapPin,
  Target,
  UserCheck,
  FileText,
  ShieldCheck,
  FileCheck,
  HelpCircle,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { Step1Data } from './Step1OrganizationInfo';
import { Step2Data } from './Step2AddressContact';
import { Step3Data } from './Step3OperationalOverview';
import { Step4Data } from './Step4Representative';
import { UploadedDocItem } from './Step5ComplianceDocuments';

interface Step6ReviewSubmitProps {
  step1: Step1Data;
  step2: Step2Data;
  step3: Step3Data;
  step4: Step4Data;
  documents: UploadedDocItem[];
  submissionNotes: string;
  onNotesChange: (notes: string) => void;
  onEditStep: (stepNumber: number) => void;
  isSubmitting: boolean;
  declarationAccepted: boolean;
  onDeclarationChange: (accepted: boolean) => void;
  error?: string | null;
}

const MANDATORY_DOC_TYPES = [
  'registration_certificate',
  'pan_card',
  'bylaws_trust_deed',
  'address_proof',
];

export function Step6ReviewSubmit({
  step1,
  step2,
  step3,
  step4,
  documents,
  submissionNotes,
  onNotesChange,
  onEditStep,
  isSubmitting,
  declarationAccepted,
  onDeclarationChange,
  error,
}: Step6ReviewSubmitProps) {
  const { t: rawT } = useLanguage();
  const t = rawT as any;

  const missingMandatoryDocs = MANDATORY_DOC_TYPES.filter(
    (type) => !documents.some((d) => d.type === type)
  );

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="border-b border-slate-200 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
            <SendHorizontal className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {t.step6_title || 'Application Review & Final Submission'}
            </h2>
            <p className="text-xs text-slate-500">
              {t.step6_desc || 'Verify all information before submitting to the platform verification committee.'}
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-3.5 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <div>{error}</div>
        </div>
      )}

      {/* Missing mandatory document warning */}
      {missingMandatoryDocs.length > 0 && (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-xl flex items-start justify-between gap-3 text-xs text-amber-900">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-amber-950">Incomplete Mandatory Documents:</span>{' '}
              {missingMandatoryDocs.length} required compliance document(s) have not been uploaded. The application cannot be submitted until all mandatory documents are attached.
            </div>
          </div>
          <button
            type="button"
            onClick={() => onEditStep(5)}
            className="px-2.5 py-1 bg-amber-200/80 hover:bg-amber-300 text-amber-950 font-bold rounded-lg text-xs shrink-0 transition-colors"
          >
            Upload Now
          </button>
        </div>
      )}

      {/* Review Sections */}
      <div className="space-y-4">
        {/* Section 1: Organization Info */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-slate-300 transition-colors">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
            <div className="flex items-center gap-2">
              <Building2 className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-bold text-slate-900">
                1. {t.step1_title || 'Organization Information'}
              </h3>
            </div>
            <button
              type="button"
              onClick={() => onEditStep(1)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 p-1 rounded hover:bg-teal-50 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>{t.edit || 'Edit'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-2 gap-x-4 text-xs">
            <div>
              <span className="text-slate-400 block text-[11px]">{t.legal_name || 'Legal Name'}</span>
              <span className="font-semibold text-slate-900">{step1.legalName || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.display_name || 'Display Name'}</span>
              <span className="font-semibold text-slate-900">{step1.displayName || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.ngo_category || 'Entity Category'}</span>
              <span className="font-semibold text-slate-900 uppercase">{step1.ngoCategory}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.registration_number || 'Registration Number'}</span>
              <span className="font-semibold text-slate-900">{step1.registrationNumber || '—'}</span>
            </div>
            {step1.registrationDate && (
              <div>
                <span className="text-slate-400 block text-[11px]">{t.registration_date || 'Registration Date'}</span>
                <span className="font-semibold text-slate-900">{step1.registrationDate}</span>
              </div>
            )}
          </div>
        </div>

        {/* Section 2: Address & Contact */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-slate-300 transition-colors">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
            <div className="flex items-center gap-2">
              <MapPin className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-bold text-slate-900">
                2. {t.step2_title || 'Registered Address & Contact'}
              </h3>
            </div>
            <button
              type="button"
              onClick={() => onEditStep(2)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 p-1 rounded hover:bg-teal-50 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>{t.edit || 'Edit'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-2 gap-x-4 text-xs">
            <div>
              <span className="text-slate-400 block text-[11px]">{t.official_email || 'Official Email'}</span>
              <span className="font-semibold text-slate-900">{step2.officialEmail || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.official_phone || 'Official Phone'}</span>
              <span className="font-semibold text-slate-900">{step2.officialPhone || '—'}</span>
            </div>
            {step2.websiteUrl && (
              <div className="sm:col-span-2">
                <span className="text-slate-400 block text-[11px]">{t.website_url || 'Website'}</span>
                <span className="font-semibold text-slate-900">{step2.websiteUrl}</span>
              </div>
            )}
            <div className="sm:col-span-2">
              <span className="text-slate-400 block text-[11px]">Registered Address</span>
              <span className="font-semibold text-slate-900">
                {step2.addressLine1}
                {step2.addressLine2 ? `, ${step2.addressLine2}` : ''}, {step2.city},{' '}
                {step2.district}, {step2.state} - {step2.postalCode}, {step2.country}
              </span>
            </div>
          </div>
        </div>

        {/* Section 3: Operational Overview */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-slate-300 transition-colors">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
            <div className="flex items-center gap-2">
              <Target className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-bold text-slate-900">
                3. {t.step3_title || 'Operational Overview'}
              </h3>
            </div>
            <button
              type="button"
              onClick={() => onEditStep(3)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 p-1 rounded hover:bg-teal-50 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>{t.edit || 'Edit'}</span>
            </button>
          </div>

          <div className="space-y-3 text-xs">
            {step3.missionStatement && (
              <div>
                <span className="text-slate-400 block text-[11px] mb-0.5">
                  {t.mission_statement || 'Mission Statement'}
                </span>
                <p className="text-slate-800 italic bg-slate-50 p-2 rounded-lg">
                  "{step3.missionStatement}"
                </p>
              </div>
            )}

            <div>
              <span className="text-slate-400 block text-[11px] mb-1">
                {t.assistance_categories || 'Assistance Categories'} ({step3.assistanceCategories.length})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {step3.assistanceCategories.map((c) => (
                  <span
                    key={c}
                    className="px-2.5 py-0.5 bg-teal-50 border border-teal-200 text-teal-900 rounded-full font-semibold text-[11px]"
                  >
                    {c.replace(/_/g, ' ')}
                  </span>
                ))}
              </div>
            </div>

            <div>
              <span className="text-slate-400 block text-[11px] mb-1">
                {t.areas_of_operation || 'Operational Districts'} ({step3.areasOfOperation.length})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {step3.areasOfOperation.map((d) => (
                  <span
                    key={d}
                    className="px-2.5 py-0.5 bg-slate-100 border border-slate-200 text-slate-800 rounded-full font-medium text-[11px]"
                  >
                    {d}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Section 4: Primary Representative */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-slate-300 transition-colors">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
            <div className="flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-bold text-slate-900">
                4. {t.step4_title || 'Primary Authorized Representative'}
              </h3>
            </div>
            <button
              type="button"
              onClick={() => onEditStep(4)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 p-1 rounded hover:bg-teal-50 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>{t.edit || 'Edit'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-2 gap-x-4 text-xs">
            <div>
              <span className="text-slate-400 block text-[11px]">{t.representative_name || 'Representative Name'}</span>
              <span className="font-semibold text-slate-900">{step4.representativeName || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.representative_designation || 'Designation'}</span>
              <span className="font-semibold text-slate-900">{step4.representativeDesignation || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.representative_email || 'Email'}</span>
              <span className="font-semibold text-slate-900">{step4.representativeEmail || '—'}</span>
            </div>
            <div>
              <span className="text-slate-400 block text-[11px]">{t.representative_phone || 'Phone'}</span>
              <span className="font-semibold text-slate-900">{step4.representativePhone || '—'}</span>
            </div>
          </div>
        </div>

        {/* Section 5: Compliance Documents Checklist */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-slate-300 transition-colors">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-teal-600" />
              <h3 className="text-sm font-bold text-slate-900">
                5. {t.step5_title || 'Compliance Documents'} ({documents.length} attached)
              </h3>
            </div>
            <button
              type="button"
              onClick={() => onEditStep(5)}
              className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 p-1 rounded hover:bg-teal-50 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>{t.edit || 'Edit'}</span>
            </button>
          </div>

          <div className="space-y-2 text-xs">
            {documents.length === 0 ? (
              <p className="text-rose-600 font-medium">No documents uploaded yet.</p>
            ) : (
              documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-200/80"
                >
                  <div className="flex items-center gap-2 truncate">
                    <FileCheck className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span className="font-medium text-slate-900 truncate">{doc.name}</span>
                    <span className="text-[11px] text-slate-400 uppercase">({doc.type.replace(/_/g, ' ')})</span>
                  </div>
                  <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-100/60 px-2 py-0.5 rounded shrink-0">
                    Verified
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Submission Notes */}
      <div className="space-y-1.5">
        <label className="block text-xs font-semibold text-slate-800">
          {t.submission_notes || 'Additional Statutory Submission Notes'} (Optional)
        </label>
        <textarea
          rows={3}
          value={submissionNotes}
          onChange={(e) => onNotesChange(e.target.value)}
          placeholder={
            t.submission_notes_placeholder ||
            'Any special explanations, statutory references, or notes for the reviewing platform officer...'
          }
          className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors"
        />
      </div>

      {/* Statutory Legal Declaration */}
      <div className="p-4 bg-slate-900 text-white rounded-xl space-y-3 shadow-md">
        <div className="flex items-center gap-2 text-amber-400">
          <ShieldCheck className="w-5 h-5 shrink-0" />
          <h4 className="text-xs font-bold uppercase tracking-wider">
            {t.statutory_declaration || 'Statutory Legal Declaration'}
          </h4>
        </div>
        <label className="flex items-start gap-3 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={declarationAccepted}
            onChange={(e) => onDeclarationChange(e.target.checked)}
            className="mt-1 h-4 w-4 rounded border-slate-700 text-teal-600 focus:ring-teal-500 cursor-pointer"
          />
          <span className="text-xs text-slate-300 leading-relaxed">
            {t.statutory_declaration_text ||
              'I hereby solemnly declare and affirm that the information furnished in this onboarding application, along with all attached statutory compliance documents, is true, complete, and authentic to the best of my knowledge. I understand that submitting false credentials constitutes an offense under applicable laws and will lead to immediate cancellation, organization disqualification, and reporting to relevant statutory authorities.'}
          </span>
        </label>
      </div>
    </div>
  );
}
