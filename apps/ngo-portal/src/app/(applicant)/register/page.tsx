'use client';

import React, { useState, useEffect, useCallback, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  UserPlus,
  LogIn,
  RotateCcw,
  Sparkles,
  SendHorizontal,
  Building2,
  Calendar,
  ArrowRight,
  ExternalLink,
  FileCheck,
  Layers,
  Copy,
  Check,
  Clock,
  Loader2,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  ApplicationDraftCreateRequest,
  ApplicationDraftUpdateRequest,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';

import { OnboardingStepper } from '@/components/onboarding/OnboardingStepper';
import { OnboardingActionBar } from '@/components/onboarding/OnboardingActionBar';
import { ApplicantAccountModal } from '@/components/onboarding/ApplicantAccountModal';

import { Step1OrganizationInfo, Step1Data } from '@/components/onboarding/Step1OrganizationInfo';
import { Step2AddressContact, Step2Data } from '@/components/onboarding/Step2AddressContact';
import { Step3OperationalOverview, Step3Data } from '@/components/onboarding/Step3OperationalOverview';
import { Step4Representative, Step4Data } from '@/components/onboarding/Step4Representative';
import { Step5ComplianceDocuments, UploadedDocItem } from '@/components/onboarding/Step5ComplianceDocuments';
import { Step6ReviewSubmit } from '@/components/onboarding/Step6ReviewSubmit';

function RegisterWizardContent() {
  const { t } = useLanguage();
  const { refreshSession } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();

  // Wizard state
  const [currentStep, setCurrentStep] = useState(1);
  const [applicationId, setApplicationId] = useState<string | null>(null);
  const [lastSavedAt, setLastSavedAt] = useState<Date | null>(null);
  const [isSavingDraft, setIsSavingDraft] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Status feedback
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [globalSuccess, setGlobalSuccess] = useState<string | null>(null);

  // Submit confirmation modal and post-submission state
  const [showSubmitModal, setShowSubmitModal] = useState(false);
  const [submittedAppId, setSubmittedAppId] = useState<string | null>(null);
  const [submittedTimestamp, setSubmittedTimestamp] = useState<Date | null>(null);
  const [copiedSubmittedId, setCopiedSubmittedId] = useState(false);

  // Auth modal
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [pendingDraftSaveAfterAuth, setPendingDraftSaveAfterAuth] = useState(false);

  // Form Data States
  const [step1, setStep1] = useState<Step1Data>({
    legalName: '',
    displayName: '',
    ngoCategory: 'society',
    registrationNumber: '',
    registrationDate: '',
  });

  const [step2, setStep2] = useState<Step2Data>({
    officialEmail: '',
    officialPhone: '+91 ',
    websiteUrl: '',
    addressLine1: '',
    addressLine2: '',
    city: 'Kolkata',
    district: 'Kolkata',
    state: 'West Bengal',
    postalCode: '700001',
    country: 'India',
  });

  const [step3, setStep3] = useState<Step3Data>({
    missionStatement: '',
    assistanceCategories: ['disaster_relief', 'healthcare'],
    areasOfOperation: ['Kolkata', 'Howrah'],
  });

  const [step4, setStep4] = useState<Step4Data>({
    representativeName: '',
    representativeDesignation: 'Secretary',
    representativeEmail: '',
    representativePhone: '+91 ',
  });

  const [documents, setDocuments] = useState<UploadedDocItem[]>([]);
  const [submissionNotes, setSubmissionNotes] = useState('');
  const [declarationAccepted, setDeclarationAccepted] = useState(false);

  // Validation error maps per step
  const [step1Errors, setStep1Errors] = useState<Partial<Record<keyof Step1Data, string>>>({});
  const [step2Errors, setStep2Errors] = useState<Partial<Record<keyof Step2Data, string>>>({});
  const [step3Errors, setStep3Errors] = useState<Partial<Record<keyof Step3Data, string>>>({});
  const [step4Errors, setStep4Errors] = useState<Partial<Record<keyof Step4Data, string>>>({});
  const [step5Errors, setStep5Errors] = useState<{ documents?: string }>({});

  // 1. Initial Load & Draft Restoration
  const loadDraftById = useCallback(async (id: string) => {
    try {
      const app = await apiClient.getApplication(id);
      if (app) {
        if (app.status !== 'draft') {
          setGlobalError(
            `Application "${app.legal_name}" is currently in "${app.status.replace(/_/g, ' ')}" status and cannot be edited in the registration wizard. Open My Applications to track status or respond to reviewer remarks.`
          );
          return;
        }
        setApplicationId(app.id);
        setStep1({
          legalName: app.legal_name || '',
          displayName: app.display_name || '',
          ngoCategory: app.ngo_category || 'society',
          registrationNumber: app.registration_number || '',
          registrationDate: app.registration_date || '',
        });
        setStep2({
          officialEmail: app.official_email || '',
          officialPhone: app.official_phone || '+91 ',
          websiteUrl: app.website_url || '',
          addressLine1: app.address_line1 || '',
          addressLine2: app.address_line2 || '',
          city: app.city || 'Kolkata',
          district: app.district || 'Kolkata',
          state: app.state || 'West Bengal',
          postalCode: app.postal_code || '',
          country: app.country || 'India',
        });
        setStep3({
          missionStatement: app.mission_statement || '',
          assistanceCategories: app.assistance_categories || [],
          areasOfOperation: app.areas_of_operation || [],
        });
        setStep4({
          representativeName: app.primary_representative_name || '',
          representativeDesignation: app.primary_representative_designation || 'Secretary',
          representativeEmail: app.primary_representative_email || '',
          representativePhone: app.primary_representative_phone || '+91 ',
        });
        if (app.documents && Array.isArray(app.documents)) {
          setDocuments(
            app.documents.map((d) => ({
              id: d.id,
              name: d.file_name,
              type: d.document_type,
              size: d.file_size_bytes,
              uploadedAt: d.created_at,
            }))
          );
        }
        setLastSavedAt(new Date(app.updated_at || app.created_at || Date.now()));
        setGlobalSuccess('Active draft restored successfully.');
      }
    } catch (err: any) {
      const status = err?.status ?? err?.statusCode;
      if (status === 404) {
        setGlobalError('The requested application draft could not be found.');
      } else if (status === 403) {
        setGlobalError('You do not have permission to access this application draft.');
      } else if (status === 401 && !err?.isUpstreamChallenge) {
        setGlobalError('Your session has expired. Please sign in to continue your draft.');
      } else {
        console.warn('Could not restore draft:', err);
      }
    }
  }, []);

  useEffect(() => {
    const appIdParam = searchParams.get('application_id');
    const stepParam = searchParams.get('step');
    if (stepParam) {
      const stepNum = parseInt(stepParam, 10);
      if (stepNum >= 1 && stepNum <= 6) setCurrentStep(stepNum);
    }

    if (appIdParam) {
      loadDraftById(appIdParam);
    } else {
      // Check if user has an existing active draft in listMyApplications
      // Only restore an actual 'draft' so users can start a fresh application after submission/rejection.
      apiClient
        .listMyApplications()
        .then((list) => {
          if (list && list.length > 0) {
            const latestDraft = list.find((a) => a.status === 'draft');
            if (latestDraft && latestDraft.id) {
              loadDraftById(latestDraft.id);
            }
          }
        })
        .catch(() => {
          // Unauthenticated or no draft
        });
    }
  }, [searchParams, loadDraftById]);

  // Form Field Updaters
  const handleStep1Change = (field: keyof Step1Data, val: string) => {
    setStep1((prev) => ({ ...prev, [field]: val }));
    if (step1Errors[field]) setStep1Errors((prev) => ({ ...prev, [field]: undefined }));
  };

  const handleStep2Change = (field: keyof Step2Data, val: string) => {
    setStep2((prev) => ({ ...prev, [field]: val }));
    if (step2Errors[field]) setStep2Errors((prev) => ({ ...prev, [field]: undefined }));
  };

  const handleStep3Change = (field: keyof Step3Data, val: any) => {
    setStep3((prev) => ({ ...prev, [field]: val }));
    if (step3Errors[field]) setStep3Errors((prev) => ({ ...prev, [field]: undefined }));
  };

  const handleStep4Change = (field: keyof Step4Data, val: string) => {
    setStep4((prev) => ({ ...prev, [field]: val }));
    if (step4Errors[field]) setStep4Errors((prev) => ({ ...prev, [field]: undefined }));
  };

  // Step Validation Logic
  const validateStep1 = (): boolean => {
    const errors: Partial<Record<keyof Step1Data, string>> = {};
    if (!step1.legalName.trim()) {
      errors.legalName = 'Legal Entity Name is mandatory.';
    }
    if (!step1.displayName.trim()) {
      errors.displayName = 'Public operating moniker is mandatory.';
    }
    if (!step1.registrationNumber.trim()) {
      errors.registrationNumber = 'Statutory registration certificate number is required.';
    }
    setStep1Errors(errors);
    return Object.keys(errors).length === 0;
  };

  const validateStep2 = (): boolean => {
    const errors: Partial<Record<keyof Step2Data, string>> = {};
    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!step2.officialEmail.trim() || !emailPattern.test(step2.officialEmail)) {
      errors.officialEmail = 'Please enter a valid official email address.';
    }
    if (!step2.officialPhone.trim() || step2.officialPhone.replace(/\D/g, '').length < 10) {
      errors.officialPhone = 'Please enter a valid 10-digit telephone number with country code.';
    }
    if (!step2.addressLine1.trim()) {
      errors.addressLine1 = 'Registered address line 1 is mandatory.';
    }
    if (!step2.city.trim()) {
      errors.city = 'City or town is required.';
    }
    if (!step2.postalCode.trim() || step2.postalCode.length !== 6) {
      errors.postalCode = 'Please enter a valid 6-digit postal PIN code.';
    }
    setStep2Errors(errors);
    return Object.keys(errors).length === 0;
  };

  const validateStep3 = (): boolean => {
    const errors: Partial<Record<keyof Step3Data, string>> = {};
    if (step3.assistanceCategories.length === 0) {
      errors.assistanceCategories = 'Select at least one active humanitarian assistance sector.';
    }
    if (step3.areasOfOperation.length === 0) {
      errors.areasOfOperation = 'Select at least one operational district.';
    }
    setStep3Errors(errors);
    return Object.keys(errors).length === 0;
  };

  const validateStep4 = (): boolean => {
    const errors: Partial<Record<keyof Step4Data, string>> = {};
    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!step4.representativeName.trim()) {
      errors.representativeName = 'Representative full name is mandatory.';
    }
    if (!step4.representativeDesignation.trim()) {
      errors.representativeDesignation = 'Statutory designation is mandatory.';
    }
    if (!step4.representativeEmail.trim() || !emailPattern.test(step4.representativeEmail)) {
      errors.representativeEmail = 'Please provide a valid direct email for the authorized representative.';
    }
    if (!step4.representativePhone.trim() || step4.representativePhone.replace(/\D/g, '').length < 10) {
      errors.representativePhone = 'Please provide a valid direct mobile number.';
    }
    setStep4Errors(errors);
    return Object.keys(errors).length === 0;
  };

  const validateStep5 = (): boolean => {
    const mandatoryTypes = ['registration_certificate', 'pan_card', 'bylaws_trust_deed', 'address_proof'];
    const missing = mandatoryTypes.filter((type) => !documents.some((d) => d.type === type));
    if (missing.length > 0) {
      setStep5Errors({
        documents: `All 4 mandatory compliance documents must be attached before final review (${missing.length} missing).`,
      });
      return false;
    }
    setStep5Errors({});
    return true;
  };

  // Draft Saving
  const handleSaveDraft = async (suppressSuccessMessage = false): Promise<string | null> => {
    setIsSavingDraft(true);
    setGlobalError(null);
    try {
      const payload: ApplicationDraftCreateRequest = {
        legal_name: step1.legalName.trim() || 'Draft Organization Name',
        display_name: step1.displayName.trim() || step1.legalName.trim() || 'Draft Operating Name',
        ngo_category: step1.ngoCategory || 'society',
        registration_number: step1.registrationNumber.trim() || 'PENDING',
        registration_date: step1.registrationDate || undefined,
        official_email: step2.officialEmail.trim() || 'draft@example-ngo.org',
        official_phone:
          step2.officialPhone.replace(/\D/g, '').length >= 10
            ? step2.officialPhone.trim()
            : '+91 00000 00000',
        website_url: step2.websiteUrl.trim() || undefined,
        address_line1: step2.addressLine1.trim() || 'Draft Address Premises',
        address_line2: step2.addressLine2.trim() || undefined,
        city: step2.city.trim() || 'Kolkata',
        district: step2.district.trim() || 'Kolkata',
        state: step2.state.trim() || 'West Bengal',
        postal_code: step2.postalCode.trim() || '700001',
        country: step2.country.trim() || 'India',
        mission_statement: step3.missionStatement.trim() || undefined,
        assistance_categories: step3.assistanceCategories,
        areas_of_operation: step3.areasOfOperation,
        primary_representative_name: step4.representativeName.trim() || 'Draft Representative',
        primary_representative_designation: step4.representativeDesignation.trim() || 'Secretary',
        primary_representative_email:
          step4.representativeEmail.trim() || step2.officialEmail.trim() || 'rep@example-ngo.org',
        primary_representative_phone:
          step4.representativePhone.replace(/\D/g, '').length >= 10
            ? step4.representativePhone.trim()
            : '+91 00000 00000',
      };

      let activeId = applicationId;
      if (!activeId) {
        const created = await apiClient.createDraftApplication(payload);
        activeId = created.id;
        setApplicationId(created.id);
      } else {
        await apiClient.updateDraftApplication(activeId, payload);
      }

      setLastSavedAt(new Date());
      if (!suppressSuccessMessage) {
        setGlobalSuccess('Draft saved successfully.');
        setTimeout(() => setGlobalSuccess(null), 4000);
      }
      return activeId;
    } catch (err: any) {
      const status = err?.status ?? err?.statusCode;
      const isGenuineUnauthorized =
        status === 401 && !err?.isUpstreamChallenge && err?.code !== 'UPSTREAM_CHALLENGE';

      if (isGenuineUnauthorized || err?.detail?.includes?.('Not authenticated')) {
        // Prompt for applicant account or login
        setIsAuthModalOpen(true);
        setPendingDraftSaveAfterAuth(true);
        setGlobalError('Please create or sign into an applicant account to save your draft.');
      } else {
        setGlobalError(getSafeUserErrorMessage(err, 'Failed to save application draft.'));
      }
      return null;
    } finally {
      setIsSavingDraft(false);
    }
  };

  // Step Navigation
  const handleNextStep = async () => {
    let isValid = false;
    if (currentStep === 1) isValid = validateStep1();
    else if (currentStep === 2) isValid = validateStep2();
    else if (currentStep === 3) isValid = validateStep3();
    else if (currentStep === 4) isValid = validateStep4();
    else if (currentStep === 5) isValid = validateStep5();
    else isValid = true;

    if (!isValid) {
      setGlobalError('Please complete all required fields on this step before continuing.');
      return;
    }

    setGlobalError(null);

    // Auto-save draft on step transition
    await handleSaveDraft(true);

    if (currentStep < 6) {
      setCurrentStep(currentStep + 1);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleBackStep = () => {
    if (currentStep > 1) {
      setGlobalError(null);
      setCurrentStep(currentStep - 1);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleJumpToStep = (stepNumber: number) => {
    setGlobalError(null);
    setCurrentStep(stepNumber);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  // Document Upload & Delete Handlers
  const handleDocumentUpload = async (type: string, file: File, base64: string) => {
    // Ensure draft is saved first so we have an applicationId
    let activeId = applicationId;
    if (!activeId) {
      activeId = await handleSaveDraft(true);
      if (!activeId) {
        throw new Error('Please sign in or save draft before uploading documents.');
      }
    }

    // Remove existing document for the same slot before replacing it to avoid orphan duplicates
    const existingForSlot = documents.find((d) => d.type === type);
    if (existingForSlot) {
      try {
        await apiClient.deleteDocument(activeId, existingForSlot.id);
      } catch {
        // Proceed with upload even if prior record was already deleted
      }
    }

    const doc = await apiClient.uploadDocument(activeId, {
      document_type: type,
      file_name: file.name,
      file_content_base64: base64,
      mime_type: file.type || 'application/pdf',
    });

    setDocuments((prev) => {
      const filtered = prev.filter((d) => d.type !== type);
      return [
        ...filtered,
        {
          id: doc.id,
          name: doc.file_name,
          type: doc.document_type,
          size: doc.file_size_bytes,
          uploadedAt: doc.created_at,
        },
      ];
    });

    setLastSavedAt(new Date());
    setGlobalSuccess(`Document "${file.name}" uploaded successfully.`);
    setTimeout(() => setGlobalSuccess(null), 3000);
  };

  const handleDocumentDelete = async (docId: string) => {
    if (!applicationId) return;
    try {
      await apiClient.deleteDocument(applicationId, docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      setLastSavedAt(new Date());
      setGlobalSuccess('Document removed.');
      setTimeout(() => setGlobalSuccess(null), 3000);
    } catch (err: any) {
      setGlobalError(getSafeUserErrorMessage(err, 'Failed to remove document.'));
    }
  };

  // Final Submission Initiation (Opens Confirmation Modal)
  const handleInitiateSubmission = async () => {
    if (isSubmitting) return;
    setGlobalError(null);

    // Validate all 5 previous steps + declaration
    const s1Valid = validateStep1();
    const s2Valid = validateStep2();
    const s3Valid = validateStep3();
    const s4Valid = validateStep4();
    const s5Valid = validateStep5();

    if (!s1Valid || !s2Valid || !s3Valid || !s4Valid || !s5Valid) {
      setGlobalError('Incomplete steps detected. Please ensure all required sections and documents are provided.');
      return;
    }

    if (!declarationAccepted) {
      setGlobalError(
        t.declaration_required_error ||
        'You must affirm and accept the statutory legal declaration before submitting.'
      );
      return;
    }

    setShowSubmitModal(true);
  };

  // Execution of Confirmed Submission
  const handleExecuteSubmission = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setGlobalError(null);

    let activeId = applicationId;
    if (!activeId) {
      activeId = await handleSaveDraft(true);
      if (!activeId) {
        setIsSubmitting(false);
        setShowSubmitModal(false);
        setGlobalError('Please sign in to complete application submission.');
        return;
      }
    }

    try {
      await apiClient.submitApplication(activeId, submissionNotes.trim() || undefined);
      setShowSubmitModal(false);
      setSubmittedAppId(activeId);
      setSubmittedTimestamp(new Date());
      setGlobalSuccess('Application submitted successfully!');
    } catch (err: any) {
      setShowSubmitModal(false);
      setGlobalError(
        getSafeUserErrorMessage(
          err,
          'Application submission failed. Please verify all mandatory documents and fields.'
        )
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCopySubmittedId = () => {
    if (!submittedAppId) return;
    navigator.clipboard.writeText(submittedAppId);
    setCopiedSubmittedId(true);
    setTimeout(() => setCopiedSubmittedId(false), 2000);
  };

  // Post-Submission Success Screen
  if (submittedAppId) {
    return (
      <div className="max-w-2xl w-full mx-auto py-4 sm:py-8 font-sans">
          <div className="bg-white border border-slate-200 rounded-3xl p-8 sm:p-10 shadow-sm text-center space-y-6 animate-scale-in">
            <div className="w-16 h-16 bg-emerald-50 border border-emerald-200 rounded-2xl flex items-center justify-center text-emerald-600 mx-auto shadow-sm">
              <CheckCircle2 className="w-9 h-9" />
            </div>

            <div className="space-y-2">
              <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
                Application Successfully Submitted!
              </h1>
              <p className="text-xs sm:text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
                Your statutory NGO registration application has been received and queued for review with the UniteCare Platform Verification Committee.
              </p>
            </div>

            {/* Application Reference ID Box */}
            <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 text-left space-y-3">
              <div className="flex items-center justify-between text-xs text-slate-500 border-b border-slate-200 pb-2">
                <span className="font-semibold text-slate-700">Official Reference Details</span>
                <span>
                  {submittedTimestamp ? submittedTimestamp.toLocaleDateString() : 'Just now'}
                </span>
              </div>

              <div className="space-y-1">
                <span className="text-[11px] text-slate-400 font-medium block">
                  Application Reference ID
                </span>
                <div className="flex items-center justify-between bg-white px-3 py-2 border border-slate-200 rounded-lg">
                  <code className="font-mono text-xs text-slate-800 font-bold select-all">
                    {submittedAppId}
                  </code>
                  <button
                    type="button"
                    onClick={handleCopySubmittedId}
                    className="p-1 hover:bg-slate-100 rounded text-slate-500 transition-colors"
                    title="Copy Reference ID"
                  >
                    {copiedSubmittedId ? (
                      <Check className="w-4 h-4 text-emerald-600" />
                    ) : (
                      <Copy className="w-4 h-4" />
                    )}
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                <div>
                  <span className="text-slate-400 block text-[11px]">Organization Name</span>
                  <span className="font-semibold text-slate-800">{step1.legalName}</span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[11px]">Registration Number</span>
                  <span className="font-semibold text-slate-800">{step1.registrationNumber}</span>
                </div>
              </div>
            </div>

            {/* Next Steps Guidance */}
            <div className="p-4 bg-sky-50 border border-sky-200 rounded-xl text-left text-xs text-sky-900 space-y-1.5">
              <span className="font-bold block text-sky-950">Next Steps & What to Expect:</span>
              <ul className="list-disc pl-4 space-y-1 text-sky-800">
                <li>Revision #1 immutable snapshot has been frozen and logged in our audit registry.</li>
                <li>The verification team typically completes compliance checks within 3–5 working days.</li>
                <li>If clarifications or document replacements are required, you will see actionable remarks in your application tracker.</li>
                <li>Upon platform admin approval, your organization will be activated on the network.</li>
              </ul>
            </div>

            {/* Navigation Actions */}
            <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
              <Link
                href={`/applications/${submittedAppId}`}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors"
              >
                <span>Track Application Status →</span>
              </Link>
              <Link
                href="/applications"
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition-colors"
              >
                <span>All Applications</span>
              </Link>
            </div>
          </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl w-full mx-auto py-2 sm:py-4 font-sans">
        {/* Page Title, Draft Status & Subtitle */}
        <div className="text-center mb-8">
          <div className="flex flex-wrap items-center justify-center gap-2 mb-3">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5 text-teal-600" />
              <span>Humanitarian Organization Self-Registration</span>
            </div>
            {isSavingDraft ? (
              <div className="inline-flex items-center gap-1.5 text-xs text-amber-700 bg-amber-50 border border-amber-200 px-2.5 py-1 rounded-full">
                <Clock className="w-3.5 h-3.5 animate-spin" />
                <span>{(t as any).draft_saving || 'Saving draft...'}</span>
              </div>
            ) : lastSavedAt ? (
              <div className="inline-flex items-center gap-1.5 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>
                  {(t as any).draft_saved_at || 'Saved at'}{' '}
                  {lastSavedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                </span>
              </div>
            ) : null}
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            {t.register_title || 'NGO Registration & Onboarding'}
          </h1>
          <p className="text-xs sm:text-sm text-slate-500 max-w-xl mx-auto mt-2 leading-relaxed">
            {t.register_subtitle ||
              'Complete the six-step statutory verification questionnaire to register your NGO on the UniteCare disaster response grid.'}
          </p>
        </div>

        {/* Six-Stage Stepper */}
        <OnboardingStepper
          currentStep={currentStep}
          onStepClick={handleJumpToStep}
          maxCompletedStep={currentStep - 1}
        />

        {/* Global Notifications */}
        {globalError && (
          <div className="mb-6 p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-3 shadow-sm animate-fade-in">
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
            <div className="flex-1">{globalError}</div>
          </div>
        )}

        {globalSuccess && (
          <div className="mb-6 p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-start gap-3 shadow-sm animate-fade-in">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            <div className="flex-1 font-medium">{globalSuccess}</div>
          </div>
        )}

        {/* Wizard Form Card */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8">
          {currentStep === 1 && (
            <Step1OrganizationInfo
              data={step1}
              onChange={handleStep1Change}
              errors={step1Errors}
            />
          )}

          {currentStep === 2 && (
            <Step2AddressContact
              data={step2}
              onChange={handleStep2Change}
              errors={step2Errors}
            />
          )}

          {currentStep === 3 && (
            <Step3OperationalOverview
              data={step3}
              onChange={handleStep3Change}
              errors={step3Errors}
            />
          )}

          {currentStep === 4 && (
            <Step4Representative
              data={step4}
              onChange={handleStep4Change}
              errors={step4Errors}
            />
          )}

          {currentStep === 5 && (
            <Step5ComplianceDocuments
              documents={documents}
              onUpload={handleDocumentUpload}
              onDelete={handleDocumentDelete}
              errors={step5Errors}
            />
          )}

          {currentStep === 6 && (
            <Step6ReviewSubmit
              step1={step1}
              step2={step2}
              step3={step3}
              step4={step4}
              documents={documents}
              submissionNotes={submissionNotes}
              onNotesChange={setSubmissionNotes}
              onEditStep={handleJumpToStep}
              isSubmitting={isSubmitting}
              declarationAccepted={declarationAccepted}
              onDeclarationChange={setDeclarationAccepted}
              error={globalError}
            />
          )}

          {/* Action Bar */}
          <OnboardingActionBar
            currentStep={currentStep}
            totalSteps={6}
            onBack={handleBackStep}
            onNext={handleNextStep}
            onSaveDraft={() => handleSaveDraft(false)}
            onSubmit={handleInitiateSubmission}
            isSavingDraft={isSavingDraft}
            isSubmitting={isSubmitting}
            canSubmit={declarationAccepted && documents.length >= 4}
          />
        </div>

      {/* Explicit Submission Confirmation Modal */}
      {showSubmitModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 font-sans animate-fade-in"
        >
          <div className="bg-white rounded-3xl max-w-lg w-full p-6 sm:p-8 shadow-2xl space-y-5 animate-scale-in">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700 shrink-0">
                <SendHorizontal className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base sm:text-lg font-bold text-slate-900">
                  Confirm Statutory Application Submission
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Review summary of legal entity registration before final dispatch.
                </p>
              </div>
            </div>

            <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 text-xs space-y-2.5">
              <div className="flex justify-between border-b border-slate-200 pb-2">
                <span className="text-slate-500">Legal Name:</span>
                <span className="font-bold text-slate-900 text-right">{step1.legalName}</span>
              </div>
              <div className="flex justify-between border-b border-slate-200 pb-2">
                <span className="text-slate-500">Registration Number:</span>
                <code className="font-mono text-slate-800">{step1.registrationNumber}</code>
              </div>
              <div className="flex justify-between border-b border-slate-200 pb-2">
                <span className="text-slate-500">Entity Category:</span>
                <span className="uppercase font-semibold text-slate-800">{step1.ngoCategory}</span>
              </div>
              <div className="flex justify-between border-b border-slate-200 pb-2">
                <span className="text-slate-500">Primary Representative:</span>
                <span className="font-semibold text-slate-800">{step4.representativeName}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Compliance Documents:</span>
                <span className="font-bold text-emerald-700">
                  {documents.length} document(s) attached
                </span>
              </div>
            </div>

            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-[11px] text-amber-900 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <strong>Statutory Affirmation:</strong> Once submitted, Revision #1 snapshot will be frozen in the official audit registry. You will not be able to edit information while under verification review.
              </div>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowSubmitModal(false)}
                disabled={isSubmitting}
                className="px-4 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition-colors disabled:opacity-50"
              >
                Back to Review
              </button>
              <button
                type="button"
                onClick={handleExecuteSubmission}
                disabled={isSubmitting}
                className="inline-flex items-center justify-center gap-1.5 px-6 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-md shadow-teal-900/20 transition-all disabled:opacity-50"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-white" />
                    <span>Submitting Application...</span>
                  </>
                ) : (
                  <span>Confirm & Submit Application</span>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Applicant Account Setup / Sign In Modal */}
      <ApplicantAccountModal
        isOpen={isAuthModalOpen}
        onClose={() => setIsAuthModalOpen(false)}
        onAuthenticated={async () => {
          setIsAuthModalOpen(false);
          setGlobalSuccess('Applicant account authenticated. Saving draft...');
          await refreshSession();
          if (pendingDraftSaveAfterAuth) {
            await handleSaveDraft(false);
            setPendingDraftSaveAfterAuth(false);
          }
        }}
      />
    </div>
  );
}

export default function RegisterWizardPage() {
  return (
    <Suspense
      fallback={
        <div className="py-16 flex items-center justify-center p-4">
          <div className="text-xs text-slate-500 font-semibold">Loading registration wizard...</div>
        </div>
      }
    >
      <RegisterWizardContent />
    </Suspense>
  );
}
