'use client';

import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import {
  FileText,
  Clock,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Archive,
  ArrowLeft,
  RefreshCw,
  Building2,
  MapPin,
  Calendar,
  Layers,
  SendHorizontal,
  UploadCloud,
  FileCheck,
  Trash2,
  Download,
  ShieldCheck,
  ShieldAlert,
  Loader2,
  ExternalLink,
  Copy,
  Check,
  HelpCircle,
  User,
  Info,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import {
  UniteCareApiClient,
  ApplicationDetail,
  CorrectionItem,
  DocumentResponse,
  ApplicationDraftUpdateRequest,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10MB
const ALLOWED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg'];

const DOCUMENT_TYPE_LABELS: Record<string, string> = {
  registration_certificate: 'Society / Trust Registration Certificate',
  pan_card: 'NGO Entity PAN Card',
  bylaws_trust_deed: 'Trust Deed / Memorandum & Bylaws',
  address_proof: 'Registered Office Address Proof',
  section_12a_80g: '12A / 80G Tax Exemption Certificate',
  fcra_certificate: 'FCRA Registration Certificate',
  annual_report: 'Annual Programmatic Report / Audited Financials',
  other: 'Supporting Compliance Document',
};

function createPortalClient() {
  return new UniteCareApiClient({
    baseUrl: typeof window !== 'undefined' ? '' : undefined,
  });
}

function buildSanitizedUpdatePayload(
  values: ApplicationDraftUpdateRequest
): ApplicationDraftUpdateRequest {
  const toNullable = (val?: string | null) => {
    if (val === undefined) return undefined;
    if (val === null) return null;
    const trimmed = val.trim();
    return trimmed.length > 0 ? trimmed : null;
  };
  return {
    ...values,
    registration_date: toNullable(values.registration_date ?? null),
    website_url: toNullable(values.website_url ?? null),
    address_line2: toNullable(values.address_line2 ?? null),
    mission_statement: toNullable(values.mission_statement ?? null),
  };
}

interface ApplicationDetailPageProps {
  params?: Promise<{ id: string }>;
  searchParams?: Promise<{ [key: string]: string | string[] | undefined }>;
}

export default function ApplicationDetailPage({
  params: pageParams,
}: ApplicationDetailPageProps) {
  const { t } = useLanguage();
  const tRef = useRef(t);
  useEffect(() => {
    tRef.current = t;
  }, [t]);
  
  let hookParams: any = null;
  try {
    hookParams = useParams();
  } catch {
    // Graceful fallback for test runners outside Next.js context
  }

  const syncParamId =
    pageParams && typeof (pageParams as any).then !== 'function'
      ? ((pageParams as any).id as string)
      : '';
  const [resolvedParamId, setResolvedParamId] = useState<string>(syncParamId);

  useEffect(() => {
    if (pageParams) {
      if (typeof (pageParams as any).then === 'function') {
        (pageParams as Promise<{ id: string }>).then((p) => {
          if (p?.id) setResolvedParamId(p.id);
        });
      } else if ((pageParams as any)?.id) {
        setResolvedParamId((pageParams as any).id);
      }
    }
  }, [pageParams]);

  const applicationId =
    (hookParams?.id as string) ||
    syncParamId ||
    resolvedParamId ||
    (typeof window !== 'undefined'
      ? window.location.pathname.split('/').filter(Boolean).pop() || ''
      : '') ||
    '';

  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState(false);

  // Correction Form State
  const [formValues, setFormValues] = useState<ApplicationDraftUpdateRequest>({});
  const [savingEdits, setSavingEdits] = useState(false);
  const [editSuccessMsg, setEditSuccessMsg] = useState<string | null>(null);

  // Document Upload State in Correction Mode
  const [uploadingDocType, setUploadingDocType] = useState<string | null>(null);
  const [docUploadError, setDocUploadError] = useState<string | null>(null);
  const [docUploadSuccess, setDocUploadSuccess] = useState<string | null>(null);
  const [failedDocRetry, setFailedDocRetry] = useState<{
    docType: string;
    fileName: string;
    mimeType: string;
    base64Data: string;
  } | null>(null);

  // Resubmission State
  const [showResubmitModal, setShowResubmitModal] = useState(false);
  const [resubmitNotes, setResubmitNotes] = useState('');
  const [resubmitting, setResubmitting] = useState(false);
  const [resubmitModalError, setResubmitModalError] = useState<string | null>(null);
  const [resubmitSuccess, setResubmitSuccess] = useState<string | null>(null);

  // Active Tab for Read-Only Inspection
  const [activeTab, setActiveTab] = useState<'details' | 'documents' | 'revisions' | 'reviews'>('details');

  const fetchDetail = useCallback(async (isManualRefresh = false) => {
    if (!applicationId) return;
    if (isManualRefresh) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    setError(null);
    try {
      const client = createPortalClient();
      const data = await client.getApplication(applicationId);
      setApplication(data);

      // Initialize form values from loaded application
      setFormValues({
        legal_name: data.legal_name,
        display_name: data.display_name,
        ngo_category: data.ngo_category,
        registration_number: data.registration_number,
        registration_date: data.registration_date,
        official_email: data.official_email,
        official_phone: data.official_phone,
        website_url: data.website_url,
        address_line1: data.address_line1,
        address_line2: data.address_line2,
        city: data.city,
        district: data.district,
        state: data.state,
        postal_code: data.postal_code,
        country: data.country,
        mission_statement: data.mission_statement,
        assistance_categories: data.assistance_categories,
        areas_of_operation: data.areas_of_operation,
        primary_representative_name: data.primary_representative_name,
        primary_representative_designation: data.primary_representative_designation,
        primary_representative_email: data.primary_representative_email,
        primary_representative_phone: data.primary_representative_phone,
      });
    } catch (err: any) {
      const tr = tRef.current;
      if (err?.isUpstreamChallenge || err?.code === 'UPSTREAM_CHALLENGE') {
        setError(getSafeUserErrorMessage(err));
      } else if (err?.status === 401) {
        setError(tr.unauthorized || 'Please sign in to view this application.');
      } else if (err?.status === 403) {
        setError(tr.forbidden || 'You do not have authorization to view this application.');
      } else if (err?.status === 404) {
        setError('Application not found.');
      } else {
        setError(getSafeUserErrorMessage(err, tr.error_state || 'Failed to load application details.'));
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [applicationId]);

  useEffect(() => {
    fetchDetail();
  }, [fetchDetail]);

  const handleCopyId = () => {
    if (!applicationId) return;
    navigator.clipboard.writeText(applicationId);
    setCopiedId(true);
    setTimeout(() => setCopiedId(false), 2000);
  };

  // Pending corrections from reviewers
  const pendingCorrections = useMemo(() => {
    if (!application?.correction_requests) return [];
    return application.correction_requests.filter((c) => c.status === 'pending');
  }, [application]);

  // Map of requested changes (normalizing legacy document key aliases for backward compatibility)
  const requestedChangesMap = useMemo(() => {
    const aliasMap: Record<string, string> = {
      trust_deed: 'bylaws_trust_deed',
      bylaws: 'bylaws_trust_deed',
      tax_exemption_12a_80g: 'section_12a_80g',
    };
    const map = new Map<string, string>();
    pendingCorrections.forEach((corr) => {
      corr.requested_changes.forEach((item) => {
        const canonicalKey = aliasMap[item.field_or_doc] || item.field_or_doc;
        map.set(canonicalKey, item.instructions);
      });
    });
    return map;
  }, [pendingCorrections]);

  // Form Change Handler
  const handleFieldChange = (field: keyof ApplicationDraftUpdateRequest, value: any) => {
    setFormValues((prev) => ({ ...prev, [field]: value }));
  };

  // Save Draft Corrections
  const handleSaveCorrections = async () => {
    if (!applicationId) return;
    setSavingEdits(true);
    setError(null);
    setEditSuccessMsg(null);
    try {
      const client = createPortalClient();
      await client.updateDraftApplication(applicationId, buildSanitizedUpdatePayload(formValues));
      setEditSuccessMsg(t.app_detail_amendments_saved || 'Draft amendments saved successfully.');
      await fetchDetail();
      setTimeout(() => setEditSuccessMsg(null), 4000);
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, 'Failed to save amendments.'));
    } finally {
      setSavingEdits(false);
    }
  };

  // Non-Destructive Atomic Document Replacement Handler
  const executeDocumentUpload = async (
    docType: string,
    fileName: string,
    mimeType: string,
    base64Data: string
  ) => {
    if (!applicationId) return;
    setDocUploadError(null);
    setDocUploadSuccess(null);
    setUploadingDocType(docType);

    try {
      const client = createPortalClient();
      // Atomic upload-first-then-replace: existing document is NEVER deleted before the new upload succeeds.
      await client.uploadDocument(applicationId, {
        document_type: docType,
        file_name: fileName,
        file_content_base64: base64Data,
        mime_type: mimeType || 'application/octet-stream',
        replace_existing: true,
      });

      setFailedDocRetry(null);
      setDocUploadSuccess(`Document "${fileName}" uploaded successfully as replacement.`);
      await fetchDetail();
      setTimeout(() => setDocUploadSuccess(null), 4000);
    } catch (err: any) {
      setFailedDocRetry({ docType, fileName, mimeType, base64Data });
      setDocUploadError(
        getSafeUserErrorMessage(
          err,
          'Failed to upload replacement document. Your previous document remains safely stored.'
        )
      );
    } finally {
      setUploadingDocType(null);
    }
  };

  const handleDocumentReplacement = async (
    docType: string,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    if (!file || !applicationId) return;

    setDocUploadError(null);
    setDocUploadSuccess(null);

    // Validate size
    if (file.size > MAX_FILE_SIZE_BYTES) {
      setDocUploadError('File size exceeds maximum permitted limit of 10MB.');
      e.target.value = '';
      return;
    }

    // Validate extension
    const ext = '.' + file.name.split('.').pop()?.toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      setDocUploadError('Invalid format. Permitted file types: PDF, PNG, JPG, JPEG.');
      e.target.value = '';
      return;
    }

    try {
      const base64Data = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          const result = reader.result as string;
          const commaIndex = result.indexOf(',');
          resolve(commaIndex >= 0 ? result.slice(commaIndex + 1) : result);
        };
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });

      await executeDocumentUpload(
        docType,
        file.name,
        file.type || 'application/octet-stream',
        base64Data
      );
    } catch (err: any) {
      setDocUploadError(getSafeUserErrorMessage(err, 'Failed to read replacement document.'));
    } finally {
      e.target.value = '';
    }
  };

  // Final Resubmit Handler
  const handleConfirmResubmit = async () => {
    if (!applicationId || resubmitting) return;
    setResubmitting(true);
    setResubmitModalError(null);
    setError(null);
    try {
      const client = createPortalClient();
      // First persist all current form field amendments
      await client.updateDraftApplication(applicationId, buildSanitizedUpdatePayload(formValues));
      // Resubmit application
      await client.resubmitApplication(applicationId, resubmitNotes.trim() || undefined);
      setShowResubmitModal(false);
      setResubmitNotes('');
      setResubmitSuccess(
        t.app_detail_resubmit_success ||
          'Application successfully resubmitted for verification review!'
      );
      await fetchDetail();
    } catch (err: any) {
      const msg = getSafeUserErrorMessage(err, 'Failed to resubmit application.');
      setResubmitModalError(msg);
      setError(msg);
    } finally {
      setResubmitting(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'draft':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
            <Clock className="w-3.5 h-3.5 text-slate-500" />
            <span>Draft</span>
          </span>
        );
      case 'submitted':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-sky-50 text-sky-800 border border-sky-200">
            <Clock className="w-3.5 h-3.5 text-sky-600" />
            <span>Submitted (Under Review)</span>
          </span>
        );
      case 'under_review':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
            <Clock className="w-3.5 h-3.5 text-amber-600 animate-pulse" />
            <span>Under Verification Review</span>
          </span>
        );
      case 'correction_requested':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-800 border border-rose-200 animate-pulse">
            <AlertCircle className="w-3.5 h-3.5 text-rose-600" />
            <span>Action Required: Correction Requested</span>
          </span>
        );
      case 'approved':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            <span>Approved & Verified</span>
          </span>
        );
      case 'rejected':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-800 border border-rose-200">
            <XCircle className="w-3.5 h-3.5 text-rose-600" />
            <span>Rejected</span>
          </span>
        );
      case 'withdrawn':
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
            <Archive className="w-3.5 h-3.5 text-slate-500" />
            <span>Withdrawn</span>
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
            <span>{status}</span>
          </span>
        );
    }
  };

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-12 flex flex-col items-center justify-center text-center">
        <Loader2 className="w-10 h-10 text-teal-600 animate-spin mb-4" />
        <h2 className="text-base font-semibold text-slate-800">Loading Application Details</h2>
        <p className="text-xs text-slate-500 mt-1">Retrieving authoritative records and revision history...</p>
      </div>
    );
  }

  if (error && !application) {
    return (
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-12">
        <div className="bg-white border border-rose-200 rounded-2xl p-8 text-center shadow-sm">
          <AlertCircle className="w-10 h-10 text-rose-600 mx-auto mb-3" />
          <h2 className="text-lg font-bold text-slate-900">Unable to Display Application</h2>
          <p className="text-xs text-slate-500 mt-1 mb-6">{error}</p>
          <Link
            href="/applications"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Back to Applications</span>
          </Link>
        </div>
      </div>
    );
  }

  if (!application) return null;

  const isCorrectionMode = application.status === 'correction_requested';

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
      {/* Top Breadcrumb & Navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-slate-200">
        <div>
          <Link
            href="/applications"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:text-teal-800 transition-colors mb-2"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>{t.app_detail_back || 'Back to All Applications'}</span>
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
              {application.legal_name}
            </h1>
            {getStatusBadge(application.status)}
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
              <Layers className="w-3.5 h-3.5 text-slate-500" />
              <span>{`Revision #${application.current_revision_number}`}</span>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 mt-2">
            <div className="flex items-center gap-1.5">
              <span>Reference ID:</span>
              <code className="bg-slate-100 px-2 py-0.5 rounded font-mono text-[11px] text-slate-700">
                {application.id}
              </code>
              <button
                type="button"
                onClick={handleCopyId}
                className="p-1 hover:bg-slate-200 rounded text-slate-500 transition-colors"
                title="Copy Application ID"
              >
                {copiedId ? (
                  <Check className="w-3.5 h-3.5 text-emerald-600" />
                ) : (
                  <Copy className="w-3.5 h-3.5" />
                )}
              </button>
            </div>
            {application.submitted_at && (
              <div className="flex items-center gap-1">
                <Calendar className="w-3.5 h-3.5 text-slate-400" />
                <span>Submitted: {new Date(application.submitted_at).toLocaleDateString()}</span>
              </div>
            )}
            <div>
              <span>Last Updated: {new Date(application.updated_at).toLocaleDateString()}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => fetchDetail(true)}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors shadow-sm disabled:opacity-50"
            title="Refresh application details"
          >
            <RefreshCw
              className={`w-4 h-4 text-slate-500 ${refreshing ? 'animate-spin' : ''}`}
            />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
        </div>
      </div>

      {/* Status Notifications & Lifecycle Banners */}
      <div className="my-6 space-y-4">
        {/* Draft Banner */}
        {application.status === 'draft' && (
          <div className="p-4 bg-slate-100 border border-slate-300 rounded-xl flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 text-xs text-slate-800">
            <div className="flex items-start gap-3">
              <Clock className="w-5 h-5 text-slate-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-bold text-sm block text-slate-900">Application in Draft State</span>
                This application has not yet been submitted for official review. You can edit information and upload compliance documents in the registration wizard.
              </div>
            </div>
            <Link
              href={`/register?application_id=${application.id}`}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shrink-0 transition-colors shadow-sm"
            >
              <span>Continue in Registration Wizard →</span>
            </Link>
          </div>
        )}

        {/* Submitted or Under Review Banner */}
        {(application.status === 'submitted' || application.status === 'under_review') && (
          <div className="p-4 bg-sky-50 border border-sky-200 rounded-xl flex items-start gap-3 text-xs text-sky-900">
            <Clock className="w-5 h-5 text-sky-600 shrink-0 mt-0.5" />
            <div>
              <span className="font-bold text-sm block text-sky-950">
                Application Under Official Verification Review
              </span>
              Your NGO application and compliance documents are queued with the UniteCare Platform Verification Committee. The snapshot for Revision #{application.current_revision_number} is frozen. If any corrections are requested by our reviewers, you will be notified here with actionable instructions.
            </div>
          </div>
        )}

        {/* Correction Requested Banner */}
        {isCorrectionMode && (
          <div className="p-5 bg-rose-50 border border-rose-300 rounded-2xl shadow-sm text-xs text-rose-900 space-y-3">
            <div className="flex items-start gap-3">
              <ShieldAlert className="w-6 h-6 text-rose-600 shrink-0 mt-0.5" />
              <div className="flex-1">
                <span className="font-extrabold text-base block text-rose-950">
                  {t.corrections_required_notice === 'The platform reviewer has requested amendments to your application.'
                    ? 'Action Required: Corrections Requested by Reviewer'
                    : t.corrections_required_notice}
                </span>
                <p className="mt-1 text-rose-800">
                  The verification reviewer has requested amendments to your application. Please review the itemized remarks below, update only the requested fields or documents, and resubmit for evaluation.
                </p>
              </div>
            </div>

            {/* Itemized Correction Requirements */}
            {pendingCorrections.map((corr) => (
              <div
                key={corr.id}
                className="bg-white/80 border border-rose-200 rounded-xl p-4 mt-3 space-y-2 text-rose-950"
              >
                <div className="flex items-center justify-between text-[11px] text-rose-700 font-semibold border-b border-rose-100 pb-2">
                  <span>General Remarks:</span>
                  <span>Requested: {new Date(corr.created_at).toLocaleString()}</span>
                </div>
                <p className="font-medium text-xs text-slate-800 italic">
                  "{corr.general_comments}"
                </p>

                <div className="pt-2">
                  <span className="font-bold text-xs text-rose-900 block mb-1">
                    Itemized Action Items ({corr.requested_changes.length}):
                  </span>
                  <div className="space-y-1.5">
                    {corr.requested_changes.map((item, idx) => (
                      <div
                        key={idx}
                        className="flex items-start gap-2 bg-rose-100/60 p-2 rounded-lg text-xs"
                      >
                        <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                        <div>
                          <strong className="text-slate-900 font-mono text-[11px]">
                            {DOCUMENT_TYPE_LABELS[item.field_or_doc] || item.field_or_doc}:
                          </strong>{' '}
                          <span className="text-slate-800">{item.instructions}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Approved Banner */}
        {application.status === 'approved' && (
          <div className="p-5 bg-emerald-50 border border-emerald-300 rounded-2xl shadow-sm text-xs text-emerald-950 space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="w-6 h-6 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <span className="font-extrabold text-base block text-emerald-950">
                    🎉 Non-Profit Organization Approved & Verified!
                  </span>
                  <p className="mt-1 text-emerald-800">
                    Your application has passed all compliance checks and verification standards. Your organization is recognized on the UniteCare network.
                  </p>
                </div>
              </div>
              <Link
                href="/overview"
                className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shrink-0 transition-colors shadow-sm"
              >
                <span>Enter NGO Workspace →</span>
              </Link>
            </div>
          </div>
        )}

        {/* Rejected Banner */}
        {application.status === 'rejected' && (
          <div className="p-5 bg-rose-50 border border-rose-300 rounded-2xl text-xs text-rose-950 space-y-3">
            <div className="flex items-start gap-3">
              <XCircle className="w-6 h-6 text-rose-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-extrabold text-base block text-rose-950">
                  Application Formally Rejected
                </span>
                <p className="mt-1 text-rose-800">
                  <strong>Administrative Decision Reason:</strong>{' '}
                  {application.rejection_reason || 'Statutory verification requirements were not fulfilled.'}
                </p>
                <div className="mt-3">
                  <Link
                    href="/register"
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold shadow-sm transition-colors"
                  >
                    <span>Submit a New Application →</span>
                  </Link>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Global Feedback Banners */}
        {resubmitSuccess && (
          <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex items-start gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            <div>{resubmitSuccess}</div>
          </div>
        )}
        {editSuccessMsg && (
          <div className="p-4 bg-teal-50 border border-teal-200 rounded-xl text-xs text-teal-800 flex items-start gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
            <div>{editSuccessMsg}</div>
          </div>
        )}
        {docUploadSuccess && (
          <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex items-start gap-2.5">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            <div>{docUploadSuccess}</div>
          </div>
        )}
        {(error || docUploadError) && (
          <div
            role="alert"
            className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-center justify-between gap-3"
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div>{error || docUploadError}</div>
            </div>
            {failedDocRetry && !uploadingDocType && (
              <button
                type="button"
                onClick={() =>
                  executeDocumentUpload(
                    failedDocRetry.docType,
                    failedDocRetry.fileName,
                    failedDocRetry.mimeType,
                    failedDocRetry.base64Data
                  )
                }
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold shrink-0 transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Retry Upload</span>
              </button>
            )}
          </div>
        )}
      </div>

      {/* Correction Workspace vs Read-Only Details */}
      {isCorrectionMode ? (
        /* ========================================================================= */
        /* CORRECTION & AMENDMENT WORKSPACE */
        /* ========================================================================= */
        <div className="space-y-8">
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-6">
            <div className="border-b border-slate-200 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold text-slate-900">
                  {t.app_detail_amend_title || 'Amend Requested Application Fields'}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {t.app_detail_amend_subtitle ||
                    'Fields requested for modification are highlighted with a badge. Other verified information is preserved.'}
                </p>
              </div>
              <button
                type="button"
                onClick={handleSaveCorrections}
                disabled={savingEdits}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition-colors disabled:opacity-50"
              >
                {savingEdits ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-600" />
                    <span>{t.app_detail_saving_amendments || 'Saving Amendments...'}</span>
                  </>
                ) : (
                  <span>{t.app_detail_save_amendments || 'Save Draft Amendments'}</span>
                )}
              </button>
            </div>

            {/* Section 1: Entity Legal Profile */}
            <div className="space-y-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                1. Legal Entity Profile
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                {/* Legal Name */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Legal Entity Name</label>
                    {requestedChangesMap.has('legal_name') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('legal_name')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.legal_name || ''}
                    onChange={(e) => handleFieldChange('legal_name', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('legal_name')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Display Name */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Public Moniker / Display Name</label>
                    {requestedChangesMap.has('display_name') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('display_name')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.display_name || ''}
                    onChange={(e) => handleFieldChange('display_name', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('display_name')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Registration Number */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Registration Number</label>
                    {requestedChangesMap.has('registration_number') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('registration_number')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.registration_number || ''}
                    onChange={(e) => handleFieldChange('registration_number', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('registration_number')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Registration Date */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Registration Date</label>
                    {requestedChangesMap.has('registration_date') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('registration_date')}
                      </span>
                    )}
                  </div>
                  <input
                    type="date"
                    value={
                      formValues.registration_date
                        ? new Date(formValues.registration_date).toISOString().split('T')[0]
                        : ''
                    }
                    onChange={(e) => handleFieldChange('registration_date', e.target.value || null)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('registration_date')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>
              </div>
            </div>

            {/* Section 2: Contact & Registered Office */}
            <div className="space-y-4 pt-4 border-t border-slate-100">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                2. Contact & Registered Office Address
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                {/* Official Email */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Official Email</label>
                    {requestedChangesMap.has('official_email') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('official_email')}
                      </span>
                    )}
                  </div>
                  <input
                    type="email"
                    value={formValues.official_email || ''}
                    onChange={(e) => handleFieldChange('official_email', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('official_email')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Official Phone */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Official Phone</label>
                    {requestedChangesMap.has('official_phone') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('official_phone')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.official_phone || ''}
                    onChange={(e) => handleFieldChange('official_phone', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('official_phone')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Address Line 1 */}
                <div className="space-y-1 sm:col-span-2">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.address_line1 || 'Address Line 1'}</label>
                    {requestedChangesMap.has('address_line1') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('address_line1')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.address_line1 || ''}
                    onChange={(e) => handleFieldChange('address_line1', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('address_line1')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Address Line 2 */}
                <div className="space-y-1 sm:col-span-2">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.address_line2 || 'Address Line 2 (Optional)'}</label>
                    {requestedChangesMap.has('address_line2') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('address_line2')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.address_line2 || ''}
                    onChange={(e) => handleFieldChange('address_line2', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('address_line2')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* City */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.city || 'City / Town'}</label>
                    {requestedChangesMap.has('city') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('city')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.city || ''}
                    onChange={(e) => handleFieldChange('city', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('city')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* District */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.district || 'District'}</label>
                    {requestedChangesMap.has('district') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('district')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.district || ''}
                    onChange={(e) => handleFieldChange('district', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('district')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* State */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.state || 'State'}</label>
                    {requestedChangesMap.has('state') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('state')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.state || ''}
                    onChange={(e) => handleFieldChange('state', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('state')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Postal Code */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.postal_code || 'Postal PIN Code'}</label>
                    {requestedChangesMap.has('postal_code') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('postal_code')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.postal_code || ''}
                    onChange={(e) => handleFieldChange('postal_code', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('postal_code')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Mission Statement */}
                <div className="space-y-1 sm:col-span-2">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">{t.mission_statement || 'Mission Statement'}</label>
                    {requestedChangesMap.has('mission_statement') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('mission_statement')}
                      </span>
                    )}
                  </div>
                  <textarea
                    rows={3}
                    value={formValues.mission_statement || ''}
                    onChange={(e) => handleFieldChange('mission_statement', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('mission_statement')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>
              </div>
            </div>

            {/* Section 3: Authorized Representative */}
            <div className="space-y-4 pt-4 border-t border-slate-100">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                3. Primary Authorized Representative
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                {/* Rep Name */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Representative Name</label>
                    {requestedChangesMap.has('primary_representative_name') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('primary_representative_name')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.primary_representative_name || ''}
                    onChange={(e) => handleFieldChange('primary_representative_name', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('primary_representative_name')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Rep Designation */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Designation</label>
                    {requestedChangesMap.has('primary_representative_designation') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('primary_representative_designation')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.primary_representative_designation || ''}
                    onChange={(e) => handleFieldChange('primary_representative_designation', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('primary_representative_designation')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Rep Email */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Direct Email</label>
                    {requestedChangesMap.has('primary_representative_email') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('primary_representative_email')}
                      </span>
                    )}
                  </div>
                  <input
                    type="email"
                    value={formValues.primary_representative_email || ''}
                    onChange={(e) => handleFieldChange('primary_representative_email', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('primary_representative_email')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>

                {/* Rep Phone */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="font-semibold text-slate-700">Direct Mobile</label>
                    {requestedChangesMap.has('primary_representative_phone') && (
                      <span className="text-[10px] font-bold text-rose-700 bg-rose-50 px-2 py-0.5 rounded border border-rose-200">
                        Amends: {requestedChangesMap.get('primary_representative_phone')}
                      </span>
                    )}
                  </div>
                  <input
                    type="text"
                    value={formValues.primary_representative_phone || ''}
                    onChange={(e) => handleFieldChange('primary_representative_phone', e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      requestedChangesMap.has('primary_representative_phone')
                        ? 'border-rose-400 bg-rose-50/20'
                        : 'border-slate-300'
                    }`}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* ========================================================================= */}
          {/* DOCUMENT REPLACEMENT SECTION */}
          {/* ========================================================================= */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                {t.app_detail_docs_replace_title || 'Compliance Documents & Replacement'}
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {t.app_detail_docs_replace_subtitle ||
                  'Replace documents requested by the verification committee. Permitted formats: PDF, PNG, JPG (up to 10MB).'}
              </p>
            </div>

            <div className="space-y-3">
              {[
                'registration_certificate',
                'pan_card',
                'bylaws_trust_deed',
                'address_proof',
                'section_12a_80g',
                'fcra_certificate',
                'annual_report',
                'other',
              ].map((slotType) => {
                const existingDoc = application.documents.find((d) => d.document_type === slotType);
                const isRequested = requestedChangesMap.has(slotType);
                const instructions = requestedChangesMap.get(slotType);
                const isUploading = uploadingDocType === slotType;

                return (
                  <div
                    key={slotType}
                    className={`p-4 border rounded-xl flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 transition-all ${
                      isRequested
                        ? 'border-rose-300 bg-rose-50/20'
                        : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <FileText
                          className={`w-4 h-4 ${
                            isRequested ? 'text-rose-600' : 'text-slate-500'
                          }`}
                        />
                        <span className="text-xs font-bold text-slate-900">
                          {DOCUMENT_TYPE_LABELS[slotType] || slotType}
                        </span>
                        {isRequested && (
                          <span className="text-[10px] font-bold text-rose-800 bg-rose-100 px-2 py-0.5 rounded border border-rose-200">
                            {t.app_detail_replacement_requested || 'Replacement Requested'}
                          </span>
                        )}
                      </div>

                      {isRequested && instructions && (
                        <p className="text-[11px] text-rose-700 italic pl-6">
                          Remark: "{instructions}"
                        </p>
                      )}

                      <div className="text-[11px] text-slate-500 pl-6">
                        {existingDoc ? (
                          <span>
                            Current File: <strong>{existingDoc.file_name}</strong> (
                            {(existingDoc.file_size_bytes / 1024).toFixed(1)} KB) • Uploaded{' '}
                            {new Date(existingDoc.created_at).toLocaleDateString()}
                          </span>
                        ) : (
                          <span className="text-slate-400">No document currently attached.</span>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 pl-6 sm:pl-0">
                      {existingDoc && (
                        <a
                          href={createPortalClient().getDocumentDownloadUrl(application.id, existingDoc.id)}
                          download
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium"
                          title="Download current file"
                        >
                          <Download className="w-3.5 h-3.5 text-slate-500" />
                          <span>{t.app_detail_view_current || 'View Current'}</span>
                        </a>
                      )}

                      {/* Upload / Replace Input */}
                      <label
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer shadow-sm transition-colors ${
                          isRequested
                            ? 'bg-rose-600 hover:bg-rose-700 text-white'
                            : 'bg-teal-600 hover:bg-teal-700 text-white'
                        } ${isUploading ? 'opacity-50 pointer-events-none' : ''}`}
                      >
                        {isUploading ? (
                          <>
                            <Loader2 className="w-3.5 h-3.5 animate-spin text-white" />
                            <span>Uploading...</span>
                          </>
                        ) : (
                          <>
                            <UploadCloud className="w-3.5 h-3.5" />
                            <span>{existingDoc ? 'Replace File' : 'Upload File'}</span>
                          </>
                        )}
                        <input
                          type="file"
                          accept=".pdf,.png,.jpg,.jpeg"
                          className="hidden"
                          disabled={isUploading}
                          onChange={(e) => handleDocumentReplacement(slotType, e)}
                        />
                      </label>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* ========================================================================= */}
          {/* FINAL RESUBMISSION ACTION BAR */}
          {/* ========================================================================= */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 text-white shadow-xl flex flex-col sm:flex-row sm:items-center sm:justify-between gap-6">
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                <SendHorizontal className="w-5 h-5 text-teal-400" />
                <span>{t.app_detail_ready_resubmit_title || 'Ready to Resubmit Application?'}</span>
              </h3>
              <p className="text-xs text-slate-300 mt-1 max-w-xl">
                Once submitted, Revision #{application.current_revision_number + 1} will be frozen and placed back in the verification queue. Reviewers will verify your amendments against requested items.
              </p>
            </div>

            <button
              type="button"
              onClick={() => {
                setResubmitModalError(null);
                setShowResubmitModal(true);
              }}
              className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-bold shadow-lg transition-all shrink-0"
            >
              <span>{t.app_detail_resubmit_btn || 'Resubmit for Review →'}</span>
            </button>
          </div>
        </div>
      ) : (
        /* ========================================================================= */
        /* READ-ONLY / SUMMARY APPLICATION VIEW */
        /* ========================================================================= */
        <div className="space-y-6">
          {/* Tabs Navigation */}
          <div className="flex items-center gap-2 border-b border-slate-200 overflow-x-auto pb-px">
            <button
              type="button"
              onClick={() => setActiveTab('details')}
              className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === 'details'
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.app_detail_tab_profile || 'Application Profile'}
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('documents')}
              className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === 'documents'
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.app_detail_tab_documents || 'Compliance Documents'} ({application.documents?.length || 0})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('revisions')}
              className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === 'revisions'
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.app_detail_tab_revisions || 'Revision History'} ({application.revisions?.length || 0})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('reviews')}
              className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors whitespace-nowrap ${
                activeTab === 'reviews'
                  ? 'border-teal-600 text-teal-700'
                  : 'border-transparent text-slate-600 hover:text-slate-900'
              }`}
            >
              {t.app_detail_tab_reviews || 'Review Decisions'} ({application.reviews?.length || 0})
            </button>
          </div>

          {/* TAB 1: DETAILS */}
          {activeTab === 'details' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Card 1: Legal Profile */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3 text-xs">
                <h3 className="font-bold text-sm text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-2">
                  <Building2 className="w-4 h-4 text-teal-600" />
                  <span>Legal & Registration Profile</span>
                </h3>
                <div className="space-y-2">
                  <div>
                    <span className="text-slate-400 block text-[11px]">Legal Entity Name</span>
                    <span className="font-semibold text-slate-900">{application.legal_name}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Operating Moniker</span>
                    <span className="font-semibold text-slate-900">{application.display_name || '—'}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Entity Category</span>
                    <span className="font-semibold text-slate-900 uppercase">{application.ngo_category}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Registration Number</span>
                    <code className="bg-slate-100 px-1.5 py-0.5 rounded text-[11px] font-mono text-slate-800">
                      {application.registration_number}
                    </code>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Registration Date</span>
                    <span className="font-semibold text-slate-900">
                      {application.registration_date
                        ? new Date(application.registration_date).toLocaleDateString()
                        : '—'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Card 2: Contact & Registered Office */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3 text-xs">
                <h3 className="font-bold text-sm text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-2">
                  <MapPin className="w-4 h-4 text-teal-600" />
                  <span>Registered Office & Contact</span>
                </h3>
                <div className="space-y-2">
                  <div>
                    <span className="text-slate-400 block text-[11px]">Official Email</span>
                    <a href={`mailto:${application.official_email}`} className="text-teal-700 hover:underline">
                      {application.official_email}
                    </a>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Official Phone</span>
                    <span className="font-semibold text-slate-900">{application.official_phone}</span>
                  </div>
                  {application.website_url && (
                    <div>
                      <span className="text-slate-400 block text-[11px]">Website</span>
                      <a
                        href={application.website_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-teal-700 hover:underline"
                      >
                        {application.website_url}
                      </a>
                    </div>
                  )}
                  <div>
                    <span className="text-slate-400 block text-[11px]">Address</span>
                    <span className="font-semibold text-slate-900 block">
                      {application.address_line1}
                      {application.address_line2 ? `, ${application.address_line2}` : ''}
                    </span>
                    <span className="text-slate-600 block mt-0.5">
                      {application.city}, {application.district}, {application.state} - {application.postal_code}
                    </span>
                  </div>
                </div>
              </div>

              {/* Card 3: Operational Scope */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3 text-xs">
                <h3 className="font-bold text-sm text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-2">
                  <Layers className="w-4 h-4 text-teal-600" />
                  <span>Mission & Humanitarian Operations</span>
                </h3>
                <div className="space-y-2">
                  {application.mission_statement && (
                    <div>
                      <span className="text-slate-400 block text-[11px]">Mission Statement</span>
                      <p className="text-slate-700 italic mt-0.5">{application.mission_statement}</p>
                    </div>
                  )}
                  <div>
                    <span className="text-slate-400 block text-[11px]">Assistance Categories</span>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {application.assistance_categories?.map((cat, idx) => (
                        <span key={idx} className="bg-teal-50 text-teal-800 border border-teal-200 px-2 py-0.5 rounded text-[11px] font-semibold">
                          {cat.replace(/_/g, ' ')}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Operating Districts</span>
                    <div className="flex flex-wrap gap-1 mt-1">
                      {application.areas_of_operation?.map((area, idx) => (
                        <span key={idx} className="bg-slate-100 text-slate-700 border border-slate-200 px-2 py-0.5 rounded text-[11px] font-medium">
                          {area}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* Card 4: Primary Representative */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-3 text-xs">
                <h3 className="font-bold text-sm text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-2">
                  <User className="w-4 h-4 text-teal-600" />
                  <span>Primary Authorized Representative</span>
                </h3>
                <div className="space-y-2">
                  <div>
                    <span className="text-slate-400 block text-[11px]">Full Name</span>
                    <span className="font-semibold text-slate-900">{application.primary_representative_name}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Designation</span>
                    <span className="font-semibold text-slate-900">{application.primary_representative_designation}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Direct Email</span>
                    <a href={`mailto:${application.primary_representative_email}`} className="text-teal-700 hover:underline">
                      {application.primary_representative_email}
                    </a>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[11px]">Direct Phone</span>
                    <span className="font-semibold text-slate-900">{application.primary_representative_phone}</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: DOCUMENTS */}
          {activeTab === 'documents' && (
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
              <h3 className="font-bold text-sm text-slate-900">
                Uploaded Compliance Documents ({application.documents?.length || 0})
              </h3>
              {application.documents?.length === 0 ? (
                <p className="text-xs text-slate-500 py-4">No compliance documents attached to this application.</p>
              ) : (
                <div className="space-y-2">
                  {application.documents?.map((doc) => (
                    <div
                      key={doc.id}
                      className="p-3.5 border border-slate-200 rounded-lg flex items-center justify-between gap-4 text-xs hover:border-slate-300 transition-colors"
                    >
                      <div className="space-y-0.5">
                        <div className="font-bold text-slate-900 flex items-center gap-2">
                          <FileText className="w-4 h-4 text-teal-600" />
                          <span>{doc.file_name}</span>
                        </div>
                        <div className="text-[11px] text-slate-500 pl-6">
                          {DOCUMENT_TYPE_LABELS[doc.document_type] || doc.document_type} •{' '}
                          {(doc.file_size_bytes / 1024).toFixed(1)} KB • Uploaded{' '}
                          {new Date(doc.created_at).toLocaleDateString()}
                        </div>
                      </div>

                      <a
                        href={createPortalClient().getDocumentDownloadUrl(application.id, doc.id)}
                        download
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm"
                      >
                        <Download className="w-3.5 h-3.5 text-slate-500" />
                        <span>{t.download || 'Download'}</span>
                      </a>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: REVISIONS */}
          {activeTab === 'revisions' && (
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
              <h3 className="font-bold text-sm text-slate-900">
                Application Revision History ({application.revisions?.length || 0})
              </h3>
              {application.revisions?.length === 0 ? (
                <p className="text-xs text-slate-500 py-4">
                  No immutable revision snapshots created yet (draft state).
                </p>
              ) : (
                <div className="space-y-3">
                  {application.revisions?.map((rev) => (
                    <div
                      key={rev.id}
                      className="p-4 border-l-4 border-teal-600 bg-slate-50 rounded-r-xl space-y-1 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-sm text-slate-900">
                          Revision #{rev.revision_number}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {new Date(rev.created_at).toLocaleString()}
                        </span>
                      </div>
                      {rev.submission_notes ? (
                        <p className="text-slate-700 italic pt-1">
                          Submission Notes: "{rev.submission_notes}"
                        </p>
                      ) : (
                        <span className="text-slate-400 italic">No submission notes recorded.</span>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 4: REVIEWS */}
          {activeTab === 'reviews' && (
            <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
              <h3 className="font-bold text-sm text-slate-900">
                Platform Verification Review Records ({application.reviews?.length || 0})
              </h3>
              {application.reviews?.length === 0 ? (
                <p className="text-xs text-slate-500 py-4">
                  No formal verification reviews conducted yet. Application is awaiting reviewer assignment.
                </p>
              ) : (
                <div className="space-y-3">
                  {application.reviews?.map((review) => (
                    <div
                      key={review.id}
                      className="p-4 border border-slate-200 rounded-xl space-y-2 text-xs"
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded font-bold uppercase text-[11px] ${
                            review.decision === 'approve'
                              ? 'bg-emerald-100 text-emerald-800'
                              : review.decision === 'reject'
                              ? 'bg-rose-100 text-rose-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {review.decision.replace(/_/g, ' ')}
                        </span>
                        <span className="text-[11px] text-slate-500">
                          {new Date(review.created_at).toLocaleString()}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Determination Reason:</span>
                        <p className="font-medium text-slate-800 mt-0.5">{review.decision_reason}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* ========================================================================= */}
      {/* RESUBMIT CONFIRMATION MODAL */}
      {/* ========================================================================= */}
      {showResubmitModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 font-sans"
        >
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4 animate-scale-in">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700 shrink-0">
                <SendHorizontal className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  {t.app_detail_resubmit_modal_title || 'Confirm Application Resubmission'}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Resubmitting will freeze Revision #{application.current_revision_number + 1} and return your application to the Platform Verification queue.
                </p>
              </div>
            </div>

            {resubmitModalError && (
              <div
                role="alert"
                className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-800 flex items-start gap-2"
              >
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <div>{resubmitModalError}</div>
              </div>
            )}

            <div className="space-y-2 text-xs">
              <label className="font-semibold text-slate-700">
                {t.app_detail_resubmit_notes_label || 'Remarks for the Verification Reviewer (Optional)'}
              </label>
              <textarea
                rows={3}
                value={resubmitNotes}
                onChange={(e) => {
                  setResubmitModalError(null);
                  setResubmitNotes(e.target.value);
                }}
                placeholder={
                  t.app_detail_resubmit_notes_placeholder ||
                  'Explain the specific changes and document replacements made in response to reviewer remarks...'
                }
                className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-xs"
              />
            </div>

            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-[11px] text-amber-900 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <strong>Lock Notice:</strong>{' '}
                {t.app_detail_resubmit_lock_notice ||
                  'Once submitted, you will not be able to edit fields until the verification committee completes its review.'}
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => {
                  setResubmitModalError(null);
                  setShowResubmitModal(false);
                }}
                disabled={resubmitting}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition-colors disabled:opacity-50"
              >
                {t.app_detail_review_changes || 'Review Changes'}
              </button>
              <button
                type="button"
                onClick={handleConfirmResubmit}
                disabled={resubmitting}
                className="inline-flex items-center justify-center gap-1.5 px-5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors disabled:opacity-50"
              >
                {resubmitting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-white" />
                    <span>{t.app_detail_resubmitting || 'Resubmitting...'}</span>
                  </>
                ) : (
                  <span>{t.app_detail_confirm_resubmit || 'Confirm & Resubmit'}</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
