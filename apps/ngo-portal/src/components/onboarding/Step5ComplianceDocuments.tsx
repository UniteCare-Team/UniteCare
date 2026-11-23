'use client';

import React, { useRef, useState } from 'react';
import {
  FileText,
  UploadCloud,
  CheckCircle2,
  AlertCircle,
  Trash2,
  FileCheck,
  RefreshCw,
  Loader2,
  ShieldCheck,
  Info,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { getSafeUserErrorMessage } from '@unitecare/api-client';

export interface UploadedDocItem {
  id: string;
  name: string;
  type: string;
  size: number;
  uploadedAt?: string;
}

interface Step5ComplianceDocumentsProps {
  documents: UploadedDocItem[];
  onUpload: (type: string, file: File, base64: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  errors: Partial<Record<string, string>>;
}

interface DocSlot {
  type: string;
  titleKey: string;
  descKey: string;
  fallbackTitle: string;
  fallbackDesc: string;
  isMandatory: boolean;
}

const DOCUMENT_SLOTS: DocSlot[] = [
  {
    type: 'registration_certificate',
    titleKey: 'doc_registration_certificate',
    descKey: 'doc_registration_certificate_desc',
    fallbackTitle: 'Society / Trust Registration Certificate',
    fallbackDesc:
      'Official registration certificate issued by the Registrar of Societies, Charity Commissioner, or MCA.',
    isMandatory: true,
  },
  {
    type: 'pan_card',
    titleKey: 'doc_pan_card',
    descKey: 'doc_pan_card_desc',
    fallbackTitle: 'NGO Entity PAN Card',
    fallbackDesc:
      "Permanent Account Number card issued by the Income Tax Department in the organization's legal name.",
    isMandatory: true,
  },
  {
    type: 'bylaws_trust_deed',
    titleKey: 'doc_trust_deed',
    descKey: 'doc_trust_deed_desc',
    fallbackTitle: 'Memorandum of Association / Trust Deed / Bylaws',
    fallbackDesc:
      'Certified copy of the Trust Deed or Memorandum of Association with Rules & Regulations.',
    isMandatory: true,
  },
  {
    type: 'address_proof',
    titleKey: 'doc_address_proof',
    descKey: 'doc_address_proof_desc',
    fallbackTitle: 'Registered Office Address Proof',
    fallbackDesc:
      "Recent utility bill (electricity, telephone) or registered rent/lease agreement in the NGO's name.",
    isMandatory: true,
  },
  {
    type: 'section_12a_80g',
    titleKey: 'doc_tax_exemption_12a_80g',
    descKey: 'doc_tax_exemption_12a_80g_desc',
    fallbackTitle: '12A / 80G Tax Exemption Certificate',
    fallbackDesc:
      'Order granting tax exemption under Section 12A / 12AB or 80G of the Income Tax Act.',
    isMandatory: false,
  },
  {
    type: 'fcra_certificate',
    titleKey: 'doc_fcra_certificate',
    descKey: 'doc_fcra_certificate_desc',
    fallbackTitle: 'FCRA Registration Certificate',
    fallbackDesc:
      'Registration certificate under the Foreign Contribution (Regulation) Act, if foreign donations are received.',
    isMandatory: false,
  },
  {
    type: 'annual_report',
    titleKey: 'doc_annual_report',
    descKey: 'doc_annual_report_desc',
    fallbackTitle: 'Annual Activity Report / Audited Financials',
    fallbackDesc:
      'Latest annual programmatic activity report or audited statement of accounts.',
    isMandatory: false,
  },
];

export function Step5ComplianceDocuments({
  documents,
  onUpload,
  onDelete,
  errors,
}: Step5ComplianceDocumentsProps) {
  const { t: rawT } = useLanguage();
  const t = rawT as any;
  const [activeUploadType, setActiveUploadType] = useState<string | null>(null);
  const [slotError, setSlotError] = useState<{ [type: string]: string }>({});
  const [failedRetryPayload, setFailedRetryPayload] = useState<{
    [type: string]: { file: File; base64: string };
  }>({});

  const mandatorySlots = DOCUMENT_SLOTS.filter((s) => s.isMandatory);
  const uploadedMandatoryCount = mandatorySlots.filter((slot) =>
    documents.some((d) => d.type === slot.type)
  ).length;

  const executeUpload = async (type: string, file: File, base64: string) => {
    setSlotError((prev) => ({ ...prev, [type]: '' }));
    setActiveUploadType(type);
    try {
      await onUpload(type, file, base64);
      setFailedRetryPayload((prev) => {
        const next = { ...prev };
        delete next[type];
        return next;
      });
    } catch (err: any) {
      setFailedRetryPayload((prev) => ({ ...prev, [type]: { file, base64 } }));
      setSlotError((prev) => ({
        ...prev,
        [type]: getSafeUserErrorMessage(
          err,
          'Document upload failed. Please retry or choose a valid file.'
        ),
      }));
    } finally {
      setActiveUploadType(null);
    }
  };

  const handleFileSelection = async (
    type: string,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setSlotError((prev) => ({ ...prev, [type]: '' }));

    // Size limit: 10MB
    if (file.size > 10 * 1024 * 1024) {
      setSlotError((prev) => ({
        ...prev,
        [type]: 'File size exceeds maximum permitted limit of 10MB.',
      }));
      e.target.value = '';
      return;
    }

    // Format verification
    const validExtensions = ['.pdf', '.png', '.jpg', '.jpeg'];
    const lowerName = file.name.toLowerCase();
    const hasValidExt = validExtensions.some((ext) => lowerName.endsWith(ext));
    if (!hasValidExt) {
      setSlotError((prev) => ({
        ...prev,
        [type]: 'Invalid format. Only PDF, PNG, and JPG files are accepted.',
      }));
      e.target.value = '';
      return;
    }

    try {
      const reader = new FileReader();
      const base64Promise = new Promise<string>((resolve, reject) => {
        reader.onload = () => {
          const res = reader.result as string;
          const base64 = res.split(',')[1];
          resolve(base64);
        };
        reader.onerror = () => reject(new Error('Failed to read file'));
      });
      reader.readAsDataURL(file);
      const base64 = await base64Promise;
      await executeUpload(type, file, base64);
    } catch (err: any) {
      setSlotError((prev) => ({
        ...prev,
        [type]: getSafeUserErrorMessage(
          err,
          'Failed to read document file. Please try again.'
        ),
      }));
    } finally {
      // Reset input value so re-selecting same file fires change
      e.target.value = '';
    }
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="border-b border-slate-200 pb-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
              <FileText className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                {t.step5_title || 'Mandatory Compliance Documents'}
              </h2>
              <p className="text-xs text-slate-500">
                {t.step5_desc || 'Statutory legal certificates and incorporation records.'}
              </p>
            </div>
          </div>

          {/* Mandatory progress badge */}
          <div
            className={`px-3 py-1 rounded-full text-xs font-semibold flex items-center gap-1.5 ${
              uploadedMandatoryCount === mandatorySlots.length
                ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                : 'bg-amber-100 text-amber-800 border border-amber-200'
            }`}
          >
            {uploadedMandatoryCount === mandatorySlots.length ? (
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            ) : (
              <AlertCircle className="w-3.5 h-3.5 text-amber-600" />
            )}
            <span>
              {uploadedMandatoryCount} of {mandatorySlots.length} Mandatory Attached
            </span>
          </div>
        </div>
      </div>

      {/* Info notice */}
      <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-xl flex items-start gap-3 text-xs text-slate-600 leading-relaxed">
        <Info className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
        <div>
          <span>
            {t.required_documents_notice ||
              'Upload clear, scanned statutory documents. All files must be in PDF, PNG, or JPG format and under 10MB in size. Verification officers examine these records during platform admission.'}
          </span>
        </div>
      </div>

      {errors.documents && (
        <div className="p-3 bg-rose-50 border border-rose-200 rounded-lg text-xs text-rose-700 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
          <span>{errors.documents}</span>
        </div>
      )}

      {/* Document Slots List */}
      <div className="space-y-4">
        {DOCUMENT_SLOTS.map((slot) => {
          const uploadedDoc = documents.find((d) => d.type === slot.type);
          const isUploading = activeUploadType === slot.type;
          const currentError = slotError[slot.type];
          const inputId = `file-input-${slot.type}`;
          const title = (t as any)[slot.titleKey] || slot.fallbackTitle;
          const desc = (t as any)[slot.descKey] || slot.fallbackDesc;

          return (
            <div
              key={slot.type}
              className={`p-4 rounded-xl border transition-all ${
                uploadedDoc
                  ? 'border-emerald-200 bg-emerald-50/20'
                  : slot.isMandatory
                    ? 'border-slate-200 bg-white hover:border-slate-300'
                    : 'border-slate-200/80 bg-slate-50/50 hover:border-slate-300'
              }`}
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                {/* Slot Info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-bold text-slate-900">{title}</span>
                    {slot.isMandatory ? (
                      <span className="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider bg-rose-50 text-rose-700 border border-rose-200 rounded-full">
                        {t.mandatory || 'Mandatory'}
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider bg-slate-100 text-slate-600 rounded-full">
                        {t.optional || 'Optional'}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-1 leading-normal">{desc}</p>
                </div>

                {/* Slot Actions / Status */}
                <div className="shrink-0 flex items-center gap-2">
                  <input
                    id={inputId}
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg"
                    className="hidden"
                    onChange={(e) => handleFileSelection(slot.type, e)}
                    disabled={isUploading}
                  />

                  {uploadedDoc ? (
                    <div className="flex items-center gap-2">
                      <label
                        htmlFor={inputId}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer shadow-sm transition-colors"
                      >
                        <RefreshCw className="w-3.5 h-3.5 text-slate-500" />
                        <span>{t.replace || 'Replace'}</span>
                      </label>
                      <button
                        type="button"
                        onClick={() => onDelete(uploadedDoc.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50 text-xs font-semibold text-rose-700 hover:bg-rose-100 transition-colors"
                        title="Delete Document"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        <span className="hidden sm:inline">{t.delete || 'Delete'}</span>
                      </button>
                    </div>
                  ) : (
                    <label
                      htmlFor={inputId}
                      className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold shadow-sm transition-all cursor-pointer ${
                        isUploading
                          ? 'bg-slate-100 text-slate-400 cursor-wait'
                          : slot.isMandatory
                            ? 'bg-teal-600 text-white hover:bg-teal-700 focus:ring-2 focus:ring-teal-500'
                            : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {isUploading ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
                          <span>{t.uploading || 'Uploading...'}</span>
                        </>
                      ) : (
                        <>
                          <UploadCloud className="w-4 h-4" />
                          <span>{t.upload_file || 'Choose File'}</span>
                        </>
                      )}
                    </label>
                  )}
                </div>
              </div>

              {/* Uploaded state pill */}
              {uploadedDoc && (
                <div className="mt-3 pt-3 border-t border-emerald-100/80 flex items-center justify-between text-xs text-slate-600 bg-white/70 p-2 rounded-lg">
                  <div className="flex items-center gap-2 truncate">
                    <FileCheck className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span className="font-semibold text-slate-800 truncate">
                      {uploadedDoc.name}
                    </span>
                    <span className="text-[11px] text-slate-400 shrink-0">
                      ({formatFileSize(uploadedDoc.size)})
                    </span>
                  </div>
                  <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded shrink-0">
                    Attached
                  </span>
                </div>
              )}

              {/* Error state with safe Retry action */}
              {currentError && (
                <div
                  role="alert"
                  className="mt-2.5 p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0 text-rose-600" />
                    <span>{currentError}</span>
                  </div>
                  {failedRetryPayload[slot.type] && !isUploading && (
                    <button
                      type="button"
                      onClick={() => {
                        const retry = failedRetryPayload[slot.type];
                        if (retry) {
                          executeUpload(slot.type, retry.file, retry.base64);
                        }
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-700 text-white font-semibold shrink-0 transition-colors"
                    >
                      <RefreshCw className="w-3 h-3" />
                      <span>Retry Upload</span>
                    </button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
