'use client';

import React, { useState, useEffect, useCallback, Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  CheckCircle2,
  UserPlus,
  LogIn,
  LogOut,
  Sparkles,
  SendHorizontal,
  Building2,
  Copy,
  Check,
  Clock,
  Loader2,
  Search,
  PlusCircle,
  Users,
  MapPin,
  Lock,
  KeyRound,
  Mail,
  Phone,
  User,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  ApplicationDraftCreateRequest,
  DocumentUploadRequest,
  EligibleOrganizationItem,
  MembershipRequestDTO,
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

type RegistrationEntryMode = 'join' | 'register-ngo';

const JOIN_ROLE_OPTIONS = [
  { value: 'needs_officer', label: 'Needs Officer' },
  { value: 'field_coordinator', label: 'Field Coordinator' },
  { value: 'branch_admin', label: 'Branch Administrator' },
  { value: 'department_operations_manager', label: 'Operations Manager' },
  { value: 'finance_manager', label: 'Finance Manager' },
  { value: 'ngo_hq_admin', label: 'HQ Administrator' },
];

function RegisterWizardContent() {
  const { t } = useLanguage();
  const { isAuthenticated, isLoading: authLoading, session, dashboard, refreshSession } = useAuth();
  const searchParams = useSearchParams();
  const signedInEmail = dashboard?.user?.email?.trim() || '';
  const signedInName = dashboard?.user?.full_name?.trim() || '';

  // Entry Mode: 'join' (Option A: Apply to Join an Existing NGO) or 'register-ngo' (Option B: Register a New NGO)
  const initialModeParam = searchParams.get('mode');
  const [entryMode, setEntryMode] = useState<RegistrationEntryMode>(
    initialModeParam === 'join' ? 'join' : 'register-ngo'
  );

  // ============================================================================
  // Option A State — Apply to Join an Existing NGO
  // ============================================================================
  const [eligibleOrgs, setEligibleOrgs] = useState<EligibleOrganizationItem[]>([]);
  const [orgSearchQuery, setOrgSearchQuery] = useState('');
  const [loadingOrgs, setLoadingOrgs] = useState(false);
  const [selectedOrgId, setSelectedOrgId] = useState<string>('');
  const [isOrgDropdownOpen, setIsOrgDropdownOpen] = useState(false);

  const [joinFullName, setJoinFullName] = useState('');
  const [joinEmail, setJoinEmail] = useState('');
  const [joinPhone, setJoinPhone] = useState('+91 ');
  const [joinPassword, setJoinPassword] = useState('');
  const [joinConfirmPassword, setJoinConfirmPassword] = useState('');
  const [joinRequestedRole, setJoinRequestedRole] = useState(JOIN_ROLE_OPTIONS[0].value);
  const [joinMessage, setJoinMessage] = useState('');
  const [isSubmittingJoin, setIsSubmittingJoin] = useState(false);
  const [isSigningOutJoin, setIsSigningOutJoin] = useState(false);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joinErrorCode, setJoinErrorCode] = useState<string | null>(null);
  const [existingAccountConflict, setExistingAccountConflict] = useState(false);
  const [submittedMembershipRequest, setSubmittedMembershipRequest] =
    useState<MembershipRequestDTO | null>(null);

  // ============================================================================
  // Option B State — Register a New NGO (6-Step Integrated Wizard)
  // ============================================================================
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
    password: '',
    confirmPassword: '',
  });

  const [documents, setDocuments] = useState<UploadedDocItem[]>([]);
  const [pendingDocPayloads, setPendingDocPayloads] = useState<
    Record<string, DocumentUploadRequest>
  >({});
  const [submissionNotes, setSubmissionNotes] = useState('');
  const [declarationAccepted, setDeclarationAccepted] = useState(false);

  // Validation error maps per step
  const [step1Errors, setStep1Errors] = useState<Partial<Record<keyof Step1Data, string>>>({});
  const [step2Errors, setStep2Errors] = useState<Partial<Record<keyof Step2Data, string>>>({});
  const [step3Errors, setStep3Errors] = useState<Partial<Record<keyof Step3Data, string>>>({});
  const [step4Errors, setStep4Errors] = useState<Partial<Record<keyof Step4Data, string>>>({});
  const [step5Errors, setStep5Errors] = useState<{ documents?: string }>({});

  // Fetch verified, active NGOs for the Option A searchable dropdown
  const fetchEligibleOrganizations = useCallback(async (search?: string) => {
    setLoadingOrgs(true);
    try {
      const res = await apiClient.listEligibleOrganizations({
        search: search?.trim() || undefined,
        limit: 50,
      });
      setEligibleOrgs(res.items || []);
    } catch {
      setEligibleOrgs([]);
    } finally {
      setLoadingOrgs(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      fetchEligibleOrganizations(orgSearchQuery);
    }, 200);
    return () => clearTimeout(timer);
  }, [orgSearchQuery, fetchEligibleOrganizations]);

  useEffect(() => {
    if (isAuthenticated) {
      if (signedInEmail) {
        setJoinEmail(signedInEmail);
      }
      if (signedInName) {
        setJoinFullName((prev) => prev || signedInName);
      }
    }
  }, [isAuthenticated, signedInEmail, signedInName]);

  const handleSignOutForNewApplicant = async () => {
    setIsSigningOutJoin(true);
    setJoinError(null);
    setJoinErrorCode(null);
    setExistingAccountConflict(false);
    try {
      await apiClient.auth.logout();
    } catch {
      // Proceed to refresh client auth context even if backend session already expired
    } finally {
      await refreshSession().catch(() => {});
      setJoinEmail('');
      setJoinFullName('');
      setJoinPassword('');
      setJoinConfirmPassword('');
      setIsSigningOutJoin(false);
    }
  };

  // Switch from Option A to Option B while preserving entered personal & NGO fields (Refinement #10)
  const handleSwitchToRegisterNewNgo = () => {
    setStep4((prev) => ({
      ...prev,
      representativeName: prev.representativeName || joinFullName,
      representativeEmail: prev.representativeEmail || joinEmail,
      representativePhone:
        prev.representativePhone && prev.representativePhone.trim() !== '+91'
          ? prev.representativePhone
          : joinPhone,
      password: prev.password || joinPassword,
      confirmPassword: prev.confirmPassword || joinConfirmPassword,
    }));
    if (orgSearchQuery.trim() && !step1.legalName.trim()) {
      setStep1((prev) => ({
        ...prev,
        legalName: orgSearchQuery.trim(),
        displayName: prev.displayName || orgSearchQuery.trim(),
      }));
    }
    setIsOrgDropdownOpen(false);
    setEntryMode('register-ngo');
  };

  // Switch from Option B to Option A while preserving entered personal fields
  const handleSwitchToJoinExistingNgo = () => {
    setJoinFullName((prev) => prev || step4.representativeName);
    setJoinEmail((prev) => prev || step4.representativeEmail);
    setJoinPhone((prev) =>
      prev && prev.trim() !== '+91' ? prev : step4.representativePhone
    );
    setJoinPassword((prev) => prev || step4.password || '');
    setJoinConfirmPassword((prev) => prev || step4.confirmPassword || '');
    setEntryMode('join');
  };

  // Submit Option A — Apply to Join an Existing NGO
  const handleJoinSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (authLoading || isSubmittingJoin) return;
    setJoinError(null);
    setJoinErrorCode(null);
    setExistingAccountConflict(false);

    if (!selectedOrgId) {
      setJoinError('Please select the NGO you are applying under from the dropdown.');
      return;
    }
    if (!joinFullName.trim() || joinFullName.trim().length < 2) {
      setJoinError('Please enter your full name.');
      return;
    }
    if (!joinRequestedRole || !JOIN_ROLE_OPTIONS.some((r) => r.value === joinRequestedRole)) {
      setJoinError('Please select a valid requested role in the NGO.');
      return;
    }

    const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!isAuthenticated) {
      if (!joinEmail.trim() || !emailPattern.test(joinEmail.trim())) {
        setJoinError('Please enter a valid login email address.');
        return;
      }
      if (!joinPassword || joinPassword.length < 8) {
        setJoinError('Password must be at least 8 characters long.');
        return;
      }
      if (joinPassword !== joinConfirmPassword) {
        setJoinError('Passwords do not match.');
        return;
      }
    }

    setIsSubmittingJoin(true);
    try {
      const cleanedPhone =
        joinPhone && joinPhone.replace(/\D/g, '').length >= 10 ? joinPhone.trim() : undefined;
      const effectiveEmail = isAuthenticated
        ? signedInEmail || joinEmail.trim() || undefined
        : joinEmail.trim();
      const created = await apiClient.submitMembershipRequest({
        organization_id: selectedOrgId,
        applicant_full_name: joinFullName.trim(),
        applicant_email: effectiveEmail,
        applicant_phone: cleanedPhone,
        password: isAuthenticated ? undefined : joinPassword,
        requested_role: joinRequestedRole,
        message: joinMessage.trim() || undefined,
      });
      await refreshSession().catch(() => {});
      setSubmittedMembershipRequest(created);
    } catch (err: any) {
      const status = err?.status ?? err?.statusCode;
      const rawCode =
        err?.raw?.error_code ||
        err?.rawBody?.error_code ||
        err?.rawError?.error_code ||
        (err?.code && err.code !== 'CONFLICT' ? err.code : null);
      if (
        status === 409 &&
        (rawCode === 'EXISTING_ACCOUNT_SIGN_IN_REQUIRED' ||
          (!rawCode && /already exists/i.test(err?.message || '')))
      ) {
        setExistingAccountConflict(true);
        setJoinErrorCode('EXISTING_ACCOUNT_SIGN_IN_REQUIRED');
        setJoinError(
          'An account with this email address already exists. Please sign in with your existing account or use password recovery to submit this membership application.'
        );
      } else {
        setJoinErrorCode(typeof rawCode === 'string' ? rawCode : null);
        setJoinError(
          getSafeUserErrorMessage(
            err,
            'Unable to submit membership application. Please check your details and try again.'
          )
        );
      }
    } finally {
      setIsSubmittingJoin(false);
    }
  };

  // 1. Initial Load & Draft Restoration
  const loadDraftById = useCallback(async (id: string) => {
    try {
      const app = await apiClient.getApplication(id);
      if (app) {
        setEntryMode('register-ngo');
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
        setStep4((prev) => ({
          ...prev,
          representativeName: app.primary_representative_name || '',
          representativeDesignation: app.primary_representative_designation || 'Secretary',
          representativeEmail: app.primary_representative_email || '',
          representativePhone: app.primary_representative_phone || '+91 ',
        }));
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
      if (stepNum >= 1 && stepNum <= 6) {
        setCurrentStep(stepNum);
        setEntryMode('register-ngo');
      }
    }

    if (appIdParam) {
      loadDraftById(appIdParam);
    } else {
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
      errors.representativeName = 'Initial administrator full name is mandatory.';
    }
    if (!step4.representativeDesignation.trim()) {
      errors.representativeDesignation = 'Statutory designation is mandatory.';
    }
    if (!step4.representativeEmail.trim() || !emailPattern.test(step4.representativeEmail)) {
      errors.representativeEmail = 'Please provide a valid direct email for the initial administrator.';
    }
    if (!step4.representativePhone.trim() || step4.representativePhone.replace(/\D/g, '').length < 10) {
      errors.representativePhone = 'Please provide a valid direct mobile number.';
    }
    if (!isAuthenticated && !applicationId) {
      if (!step4.password || step4.password.length < 8) {
        errors.password = 'Login password must be at least 8 characters long.';
      }
      if (step4.password !== step4.confirmPassword) {
        errors.confirmPassword = 'Passwords do not match.';
      }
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

  const buildBaseDraftPayload = (): ApplicationDraftCreateRequest => ({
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
  });

  // Draft Saving (uses atomic registerNgo when creating a new NGO with initial administrator credentials)
  const handleSaveDraft = async (suppressSuccessMessage = false): Promise<string | null> => {
    setIsSavingDraft(true);
    setGlobalError(null);
    try {
      const payload = buildBaseDraftPayload();
      let activeId = applicationId;

      if (!activeId) {
        if (!isAuthenticated && step4.password && step4.password.length >= 8 && step4.representativeEmail.trim()) {
          const created = await apiClient.registerNgo({
            ...payload,
            password: step4.password,
            documents: Object.values(pendingDocPayloads),
            submit_immediately: false,
          });
          activeId = created.id;
          setApplicationId(created.id);
          setPendingDocPayloads({});
          if (created.documents && created.documents.length > 0) {
            setDocuments(
              created.documents.map((d) => ({
                id: d.id,
                name: d.file_name,
                type: d.document_type,
                size: d.file_size_bytes,
                uploadedAt: d.created_at,
              }))
            );
          }
          await refreshSession().catch(() => {});
        } else if (!isAuthenticated && suppressSuccessMessage) {
          // On intermediate step transitions (Steps 1-3) before Step 4 credentials are entered,
          // keep draft progress in memory without interrupting the wizard with an auth modal.
          setLastSavedAt(new Date());
          return null;
        } else {
          const created = await apiClient.createDraftApplication(payload);
          activeId = created.id;
          setApplicationId(created.id);
        }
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
      const rawCode = err?.rawBody?.error_code || err?.code;
      const isGenuineUnauthorized =
        status === 401 && !err?.isUpstreamChallenge && err?.code !== 'UPSTREAM_CHALLENGE';

      if (status === 409 && rawCode === 'EXISTING_ACCOUNT_SIGN_IN_REQUIRED') {
        setIsAuthModalOpen(true);
        setPendingDraftSaveAfterAuth(true);
        setGlobalError(
          'An account with this initial administrator email already exists. Please sign in with your existing account to continue.'
        );
      } else if (status === 409 && rawCode === 'DUPLICATE_ORGANIZATION_REGISTRATION') {
        setGlobalError(
          'An active, verified NGO with this registration number already exists on UniteCare. Please switch to "Apply to Join an Existing NGO" instead.'
        );
      } else if (isGenuineUnauthorized || err?.detail?.includes?.('Not authenticated')) {
        setIsAuthModalOpen(true);
        setPendingDraftSaveAfterAuth(true);
        setGlobalError(
          'Please complete Step 4 initial administrator login credentials or sign in to save your draft.'
        );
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

    // Auto-save draft on step transition; Step 4 -> Step 5 requires persisted application/account
    // so compliance documents upload directly to private backend storage with real verification.
    const savedId = await handleSaveDraft(true);
    if (currentStep === 4 && !savedId && !applicationId) {
      return;
    }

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
    let activeId = applicationId;
    if (!activeId) {
      activeId = await handleSaveDraft(true);
    }

    if (!activeId) {
      throw new Error(
        'Unable to initialize your NGO application draft before uploading documents. Please verify Step 4 details and try again.'
      );
    }

    // Atomic non-destructive upload/replacement: backend uploads and verifies the new object FIRST
    // and only swaps metadata on success, keeping any existing document intact on failure.
    const doc = await apiClient.uploadDocument(activeId, {
      document_type: type,
      file_name: file.name,
      file_content_base64: base64,
      mime_type: file.type || 'application/octet-stream',
      replace_existing: true,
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
    setGlobalSuccess(`Document "${file.name}" uploaded and stored privately.`);
    setTimeout(() => setGlobalSuccess(null), 3000);
  };

  const handleDocumentDelete = async (docId: string) => {
    const targetDoc = documents.find((d) => d.id === docId);
    if (docId.startsWith('staged-') || !applicationId) {
      if (targetDoc) {
        setPendingDocPayloads((prev) => {
          const next = { ...prev };
          delete next[targetDoc.type];
          return next;
        });
      }
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      return;
    }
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

    try {
      let activeId = applicationId;
      if (!activeId && (!isAuthenticated || Object.keys(pendingDocPayloads).length > 0)) {
        const payload = buildBaseDraftPayload();
        const created = await apiClient.registerNgo({
          ...payload,
          password: step4.password || undefined,
          documents: Object.values(pendingDocPayloads),
          submit_immediately: true,
          submission_notes: submissionNotes.trim() || undefined,
        });
        activeId = created.id;
        setApplicationId(created.id);
        setPendingDocPayloads({});
        await refreshSession().catch(() => {});
      } else {
        if (!activeId) {
          activeId = await handleSaveDraft(true);
          if (!activeId) {
            setIsSubmitting(false);
            setShowSubmitModal(false);
            setGlobalError('Please sign in to complete application submission.');
            return;
          }
        }
        await apiClient.submitApplication(activeId, submissionNotes.trim() || undefined);
      }

      setShowSubmitModal(false);
      setSubmittedAppId(activeId);
      setSubmittedTimestamp(new Date());
      setGlobalSuccess('Application submitted successfully!');
    } catch (err: any) {
      setShowSubmitModal(false);
      const status = err?.status ?? err?.statusCode;
      const rawCode = err?.rawBody?.error_code || err?.code;
      if (status === 409 && rawCode === 'EXISTING_ACCOUNT_SIGN_IN_REQUIRED') {
        setIsAuthModalOpen(true);
        setGlobalError(
          'An account with this initial administrator email already exists. Please sign in with your existing account to submit.'
        );
      } else {
        setGlobalError(
          getSafeUserErrorMessage(
            err,
            'Application submission failed. Please verify all mandatory documents and fields.'
          )
        );
      }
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

  const selectedOrg = eligibleOrgs.find((o) => o.id === selectedOrgId) || null;

  // ============================================================================
  // Option A Post-Submission Success Screen
  // ============================================================================
  if (submittedMembershipRequest) {
    return (
      <div className="max-w-2xl w-full mx-auto py-4 sm:py-8 font-sans">
        <div
          data-testid="membership-request-success-card"
          className="bg-white border border-slate-200 rounded-3xl p-8 sm:p-10 shadow-sm text-center space-y-6 animate-scale-in"
        >
          <div className="w-16 h-16 bg-emerald-50 border border-emerald-200 rounded-2xl flex items-center justify-center text-emerald-600 mx-auto shadow-sm">
            <CheckCircle2 className="w-9 h-9" />
          </div>

          <div className="space-y-2">
            <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
              Membership Application Submitted
            </h1>
            <p className="text-xs sm:text-sm text-slate-600 max-w-md mx-auto leading-relaxed">
              Your application to join{' '}
              <strong className="text-slate-900">
                {submittedMembershipRequest.organization_name || selectedOrg?.name || 'the selected NGO'}
              </strong>{' '}
              has been submitted and is awaiting approval from the NGO administrator.
            </p>
          </div>

          <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 text-left text-xs space-y-2.5">
            <div className="flex justify-between border-b border-slate-200 pb-2">
              <span className="text-slate-500">Organization:</span>
              <span className="font-bold text-slate-900">
                {submittedMembershipRequest.organization_name || selectedOrg?.name}
              </span>
            </div>
            <div className="flex justify-between border-b border-slate-200 pb-2">
              <span className="text-slate-500">Applicant Name:</span>
              <span className="font-semibold text-slate-800">
                {submittedMembershipRequest.applicant_full_name}
              </span>
            </div>
            <div className="flex justify-between border-b border-slate-200 pb-2">
              <span className="text-slate-500">Login Email:</span>
              <span className="font-semibold text-slate-800">
                {submittedMembershipRequest.applicant_email}
              </span>
            </div>
            <div className="flex justify-between border-b border-slate-200 pb-2">
              <span className="text-slate-500">Requested Role:</span>
              <span className="font-semibold text-slate-800 capitalize">
                {submittedMembershipRequest.requested_role.replace(/_/g, ' ')}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Current Status:</span>
              <span className="font-bold text-amber-700">Pending NGO Administrator Review</span>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
            <Link
              href="/applications"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors"
            >
              <span>Track Membership Status →</span>
            </Link>
            <Link
              href="/login"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-sm transition-colors"
            >
              <span>Go to Sign In</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  // ============================================================================
  // Option B Post-Submission Success Screen
  // ============================================================================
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
              <li>Your initial administrator account is active for tracking onboarding status and responding to review remarks.</li>
              <li>If clarifications or document replacements are required, you will see actionable remarks in your application tracker.</li>
              <li>Upon Platform Admin approval, your organization operational workspace will be activated.</li>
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
      {/* Unified Entry Page Header */}
      <div className="text-center mb-6">
        <div className="flex flex-wrap items-center justify-center gap-2 mb-3">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-xs font-semibold">
            <Sparkles className="w-3.5 h-3.5 text-teal-600" />
            <span>{t.register_title || 'NGO Onboarding & Self-Registration'}</span>
          </div>
          {entryMode === 'register-ngo' && isSavingDraft ? (
            <div className="inline-flex items-center gap-1.5 text-xs text-amber-700 bg-amber-50 border border-amber-200 px-2.5 py-1 rounded-full">
              <Clock className="w-3.5 h-3.5 animate-spin" />
              <span>{(t as any).draft_saving || 'Saving draft...'}</span>
            </div>
          ) : entryMode === 'register-ngo' && lastSavedAt ? (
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
          Join or Register an NGO
        </h1>
        <p className="text-xs sm:text-sm text-slate-500 max-w-xl mx-auto mt-2 leading-relaxed">
          Choose whether you want to join an existing NGO or register a new NGO on UniteCare.
        </p>
      </div>

      {/* Two-Path Selector Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
        <button
          type="button"
          data-testid="mode-join-existing-ngo"
          onClick={handleSwitchToJoinExistingNgo}
          className={`text-left p-5 rounded-2xl border-2 transition-all flex items-start gap-3.5 ${
            entryMode === 'join'
              ? 'border-teal-600 bg-teal-50/40 shadow-sm ring-2 ring-teal-500/20'
              : 'border-slate-200 bg-white hover:border-slate-300'
          }`}
        >
          <div
            className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
              entryMode === 'join'
                ? 'bg-teal-600 text-white'
                : 'bg-slate-100 text-slate-600'
            }`}
          >
            <Users className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-900">
              Apply to Join an Existing NGO
            </div>
            <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">
              Select a verified NGO from the directory, enter your personal details, and submit a membership application for NGO administrator review.
            </p>
          </div>
        </button>

        <button
          type="button"
          data-testid="mode-register-new-ngo"
          onClick={handleSwitchToRegisterNewNgo}
          className={`text-left p-5 rounded-2xl border-2 transition-all flex items-start gap-3.5 ${
            entryMode === 'register-ngo'
              ? 'border-teal-600 bg-teal-50/40 shadow-sm ring-2 ring-teal-500/20'
              : 'border-slate-200 bg-white hover:border-slate-300'
          }`}
        >
          <div
            className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
              entryMode === 'register-ngo'
                ? 'bg-teal-600 text-white'
                : 'bg-slate-100 text-slate-600'
            }`}
          >
            <Building2 className="w-5 h-5" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-900">
              Register a New NGO
            </div>
            <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">
              Register a new NGO on UniteCare and establish your initial administrator login credentials in one seamless process.
            </p>
          </div>
        </button>
      </div>

      {/* ==================================================================== */}
      {/* OPTION A: Apply to Join an Existing NGO                              */}
      {/* ==================================================================== */}
      {entryMode === 'join' && (
        <div
          data-testid="join-existing-ngo-panel"
          className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 space-y-6"
        >
          <div className="border-b border-slate-200 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Apply to Join an Existing NGO
              </h2>
              <p className="text-xs text-slate-500">
                Your membership request will be reviewed by the selected NGO&apos;s authorized administrator.
              </p>
            </div>
            {!isAuthenticated ? (
              <Link
                href="/login"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:text-teal-800"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Already have an account? Sign in</span>
              </Link>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <span
                  data-testid="join-signed-in-indicator"
                  className="text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full"
                >
                  Signed in ({signedInEmail || (session?.user_id ? `User ${session.user_id.slice(0, 8)}` : 'Authenticated')})
                </span>
                <button
                  type="button"
                  data-testid="join-signout-switch-account-btn"
                  disabled={isSigningOutJoin}
                  onClick={handleSignOutForNewApplicant}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-slate-700 hover:text-rose-700 bg-slate-100 hover:bg-rose-50 border border-slate-200 hover:border-rose-200 px-2.5 py-1 rounded-full transition-colors disabled:opacity-50"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>{isSigningOutJoin ? 'Signing out...' : 'Sign out to use another account'}</span>
                </button>
              </div>
            )}
          </div>

          {joinError && (
            <div
              role="alert"
              data-testid="join-error-banner"
              className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 space-y-2"
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <div className="flex-1">{joinError}</div>
              </div>
              {existingAccountConflict && (
                <div className="flex flex-wrap items-center gap-3 pl-6 pt-1">
                  <Link
                    href="/login"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-800 text-white text-xs font-bold transition-colors"
                  >
                    <LogIn className="w-3.5 h-3.5" />
                    <span>Sign In with Existing Account</span>
                  </Link>
                  <Link
                    href="/forgot-password"
                    className="text-xs font-semibold text-rose-800 underline hover:text-rose-950"
                  >
                    Forgot Password?
                  </Link>
                </div>
              )}
              {joinErrorCode === 'SIGNED_IN_ACCOUNT_MISMATCH' && (
                <div className="flex flex-wrap items-center gap-3 pl-6 pt-1">
                  <button
                    type="button"
                    data-testid="join-mismatch-signout-btn"
                    disabled={isSigningOutJoin}
                    onClick={handleSignOutForNewApplicant}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-800 text-white text-xs font-bold transition-colors disabled:opacity-50"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    <span>Sign Out &amp; Apply with Another Account</span>
                  </button>
                </div>
              )}
              {(joinErrorCode === 'ALREADY_ACTIVE_NGO_MEMBER' ||
                joinErrorCode === 'ALREADY_ACTIVE_BRANCH_MEMBER') && (
                <div className="flex flex-wrap items-center gap-3 pl-6 pt-1">
                  <Link
                    href="/overview"
                    data-testid="join-existing-member-workspace-link"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold transition-colors"
                  >
                    <span>Open NGO Workspace →</span>
                  </Link>
                </div>
              )}
              {joinErrorCode === 'ALREADY_HAS_REQUESTED_ROLE' && (
                <div className="flex flex-wrap items-center gap-3 pl-6 pt-1">
                  <Link
                    href={joinRequestedRole === 'needs_officer' ? '/officer/overview' : '/overview'}
                    data-testid="join-existing-role-workspace-link"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold transition-colors"
                  >
                    <span>
                      {joinRequestedRole === 'needs_officer'
                        ? 'Open Needs Officer Workspace →'
                        : 'Open NGO Workspace →'}
                    </span>
                  </Link>
                </div>
              )}
              {joinErrorCode === 'PENDING_MEMBERSHIP_REQUEST_EXISTS' && (
                <div className="flex flex-wrap items-center gap-3 pl-6 pt-1">
                  <Link
                    href="/applications"
                    data-testid="join-pending-request-tracker-link"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-700 hover:bg-amber-800 text-white text-xs font-bold transition-colors"
                  >
                    <span>Track Membership Status →</span>
                  </Link>
                </div>
              )}
            </div>
          )}

          <form onSubmit={handleJoinSubmit} className="space-y-5">
            {/* Searchable NGO Dropdown */}
            <div className="space-y-2">
              <label
                htmlFor="ngo-search-input"
                className="block text-xs font-bold text-slate-800"
              >
                Which NGO are you applying under? <span className="text-rose-500">*</span>
              </label>

              <div className="relative">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                <input
                  id="ngo-search-input"
                  type="text"
                  value={orgSearchQuery}
                  onFocus={() => setIsOrgDropdownOpen(true)}
                  onChange={(e) => {
                    setOrgSearchQuery(e.target.value);
                    setIsOrgDropdownOpen(true);
                  }}
                  placeholder="Search verified NGOs by name, city, or district..."
                  className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
                />
              </div>

              {/* Select element for direct form accessibility + E2E selection */}
              <select
                aria-label="Which NGO are you applying under?"
                data-testid="eligible-ngo-select"
                value={selectedOrgId}
                onChange={(e) => {
                  if (e.target.value === '__REGISTER_NEW_NGO__') {
                    handleSwitchToRegisterNewNgo();
                    return;
                  }
                  setSelectedOrgId(e.target.value);
                }}
                className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
              >
                <option value="">
                  {loadingOrgs
                    ? 'Loading verified NGOs...'
                    : eligibleOrgs.length === 0
                      ? 'No matching verified NGO found — select + Register a New NGO below'
                      : '-- Select a verified NGO --'}
                </option>
                {eligibleOrgs.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.display_name || org.name} ({org.city}, {org.state_province})
                  </option>
                ))}
                <option value="__REGISTER_NEW_NGO__">+ Register a New NGO</option>
              </select>

              {/* Interactive Searchable Dropdown List with "+ Register a New NGO" at bottom */}
              {isOrgDropdownOpen && (
                <div
                  data-testid="ngo-searchable-dropdown-list"
                  className="border border-slate-200 rounded-xl bg-white shadow-md overflow-hidden divide-y divide-slate-100 max-h-60 overflow-y-auto"
                >
                  {eligibleOrgs.length === 0 ? (
                    <div className="p-3.5 text-xs text-slate-500">
                      No verified NGO matches &quot;{orgSearchQuery}&quot;. Is your NGO not listed?
                    </div>
                  ) : (
                    eligibleOrgs.map((org) => (
                      <button
                        key={org.id}
                        type="button"
                        onClick={() => {
                          setSelectedOrgId(org.id);
                          setOrgSearchQuery(org.display_name || org.name);
                          setIsOrgDropdownOpen(false);
                        }}
                        className={`w-full text-left px-4 py-2.5 text-xs flex items-center justify-between hover:bg-teal-50/60 transition-colors ${
                          selectedOrgId === org.id ? 'bg-teal-50 font-semibold text-teal-900' : 'text-slate-800'
                        }`}
                      >
                        <div>
                          <div className="font-bold text-slate-900">
                            {org.display_name || org.name}
                          </div>
                          {org.display_name && org.display_name !== org.name && (
                            <div className="text-[11px] text-slate-500">Legal: {org.name}</div>
                          )}
                        </div>
                        <div className="flex items-center gap-1 text-[11px] text-slate-500">
                          <MapPin className="w-3 h-3" />
                          <span>
                            {org.city}, {org.state_province}
                          </span>
                        </div>
                      </button>
                    ))
                  )}
                  <button
                    type="button"
                    data-testid="dropdown-register-new-ngo-btn"
                    onClick={handleSwitchToRegisterNewNgo}
                    className="w-full text-left px-4 py-3 text-xs font-bold text-teal-700 bg-teal-50/50 hover:bg-teal-100/70 flex items-center gap-2 transition-colors"
                  >
                    <PlusCircle className="w-4 h-4 text-teal-600" />
                    <span>+ Register a New NGO (My NGO is not listed)</span>
                  </button>
                </div>
              )}
            </div>

            {/* Requested Role */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">
                  Your Full Name <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                  <input
                    type="text"
                    required
                    value={joinFullName}
                    onChange={(e) => setJoinFullName(e.target.value)}
                    placeholder="e.g. Rohit Sharma"
                    className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">
                  Requested Role in NGO <span className="text-rose-500">*</span>
                </label>
                <select
                  aria-label="Requested Role in NGO"
                  required
                  value={joinRequestedRole}
                  onChange={(e) => setJoinRequestedRole(e.target.value)}
                  className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
                >
                  {JOIN_ROLE_OPTIONS.map((r) => (
                    <option key={r.value} value={r.value}>
                      {r.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Contact & Login Credentials */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">
                  Login Email Address <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                  <input
                    type="email"
                    required={!isAuthenticated}
                    readOnly={Boolean(isAuthenticated && signedInEmail)}
                    value={joinEmail}
                    onChange={(e) => setJoinEmail(e.target.value)}
                    placeholder="rohit.sharma@example.org"
                    className={`w-full pl-9 pr-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                      isAuthenticated && signedInEmail
                        ? 'bg-slate-50 text-slate-600 cursor-not-allowed'
                        : 'bg-white text-slate-900'
                    }`}
                  />
                </div>
                {isAuthenticated && (
                  <p className="text-[11px] text-slate-500 mt-1">
                    Submitting under your currently signed-in account. Sign out above to apply with a different email.
                  </p>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">
                  Mobile Number
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                  <input
                    type="tel"
                    value={joinPhone}
                    onChange={(e) => setJoinPhone(e.target.value)}
                    placeholder="+91 98300 12345"
                    className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
                  />
                </div>
              </div>
            </div>

            {!isAuthenticated && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-800 mb-1">
                    Create Password <span className="text-rose-500">*</span>
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                    <input
                      type="password"
                      required
                      minLength={8}
                      maxLength={128}
                      value={joinPassword}
                      onChange={(e) => setJoinPassword(e.target.value)}
                      placeholder="Minimum 8 characters"
                      className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-800 mb-1">
                    Confirm Password <span className="text-rose-500">*</span>
                  </label>
                  <div className="relative">
                    <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-3 pointer-events-none" />
                    <input
                      type="password"
                      required
                      minLength={8}
                      maxLength={128}
                      value={joinConfirmPassword}
                      onChange={(e) => setJoinConfirmPassword(e.target.value)}
                      placeholder="Re-enter password"
                      className="w-full pl-9 pr-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
                    />
                  </div>
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-800 mb-1">
                Introduction / Note to NGO Administrator (Optional)
              </label>
              <textarea
                rows={2}
                value={joinMessage}
                onChange={(e) => setJoinMessage(e.target.value)}
                placeholder="Share your role, branch, or how you would like to contribute..."
                className="w-full px-3.5 py-2 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-900"
              />
            </div>

            <div className="pt-2 flex flex-col sm:flex-row items-center justify-between gap-3 border-t border-slate-100">
              <button
                type="button"
                onClick={handleSwitchToRegisterNewNgo}
                className="text-xs font-bold text-teal-700 hover:text-teal-800 hover:underline"
              >
                My NGO is not listed — + Register a New NGO
              </button>

              <button
                type="submit"
                disabled={isSubmittingJoin || authLoading}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm transition-colors disabled:opacity-50"
              >
                {isSubmittingJoin ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Submitting Application...</span>
                  </>
                ) : (
                  <>
                    <UserPlus className="w-4 h-4" />
                    <span>Submit Application to Join NGO</span>
                  </>
                )}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ==================================================================== */}
      {/* OPTION B: Register a New NGO (6-Step Integrated Wizard)              */}
      {/* ==================================================================== */}
      {entryMode === 'register-ngo' && (
        <>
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
                requirePassword={!isAuthenticated && !applicationId}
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
        </>
      )}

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
                <span className="text-slate-500">Initial Administrator:</span>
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
          setGlobalSuccess('Account authenticated. Saving draft...');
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
