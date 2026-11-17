'use client';

import React, { useState, useEffect, useCallback, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  UserPlus,
  LogIn,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import {
  ApplicationDraftCreateRequest,
  ApplicationDraftUpdateRequest,
} from '@unitecare/api-client';

import { OnboardingHeader } from '@/components/onboarding/OnboardingHeader';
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
      console.warn('Could not restore draft:', err);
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
      // Check if user has an existing draft in listMyApplications
      apiClient
        .listMyApplications()
        .then((list) => {
          if (list && list.length > 0) {
            const latestDraft = list.find(
              (a) => a.status === 'draft' || a.status === 'correction_requested'
            ) || list[0];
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
      if (err?.status === 401 || err?.statusCode === 401 || err?.detail?.includes('Not authenticated')) {
        // Prompt for applicant account or login
        setIsAuthModalOpen(true);
        setPendingDraftSaveAfterAuth(true);
        setGlobalError('Please create or sign into an applicant account to save your draft.');
      } else {
        setGlobalError(err?.detail || err?.message || 'Failed to save application draft.');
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
      setGlobalError(err?.detail || err?.message || 'Failed to remove document.');
    }
  };

  // Final Submission
  const handleSubmitApplication = async () => {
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

    let activeId = applicationId;
    if (!activeId) {
      activeId = await handleSaveDraft(true);
      if (!activeId) {
        setGlobalError('Please sign in to complete application submission.');
        return;
      }
    }

    setIsSubmitting(true);
    try {
      await apiClient.submitApplication(activeId, submissionNotes.trim() || undefined);
      setGlobalSuccess('Application submitted successfully! Redirecting to application tracking...');
      setTimeout(() => {
        router.push(`/applications/${activeId}`);
      }, 1200);
    } catch (err: any) {
      setGlobalError(
        err?.detail ||
        err?.message ||
        'Application submission failed. Please verify all mandatory documents and fields.'
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      {/* Enterprise Header */}
      <OnboardingHeader lastSavedAt={lastSavedAt} isSavingDraft={isSavingDraft} />

      {/* Main Container */}
      <main className="flex-1 max-w-4xl w-full mx-auto px-4 sm:px-6 py-8">
        {/* Page Title & Subtitle */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-xs font-semibold mb-3">
            <Sparkles className="w-3.5 h-3.5 text-teal-600" />
            <span>Humanitarian Organization Self-Registration</span>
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
            onSubmit={handleSubmitApplication}
            isSavingDraft={isSavingDraft}
            isSubmitting={isSubmitting}
            canSubmit={declarationAccepted && documents.length >= 4}
          />
        </div>
      </main>

      {/* Applicant Account Setup / Sign In Modal */}
      <ApplicantAccountModal
        isOpen={isAuthModalOpen}
        onClose={() => setIsAuthModalOpen(false)}
        onAuthenticated={() => {
          setIsAuthModalOpen(false);
          setGlobalSuccess('Applicant account authenticated. Saving draft...');
          if (pendingDraftSaveAfterAuth) {
            handleSaveDraft(false);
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
        <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
          <div className="text-xs text-slate-500 font-semibold">Loading registration wizard...</div>
        </div>
      }
    >
      <RegisterWizardContent />
    </Suspense>
  );
}
