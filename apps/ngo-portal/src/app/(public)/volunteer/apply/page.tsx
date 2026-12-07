'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  Building2,
  User,
  MapPin,
  Clock,
  ShieldCheck,
  FileCheck,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  Search,
  Loader2,
  Plus,
  Trash2,
  Copy,
  Check,
  AlertTriangle,
} from 'lucide-react';
import type {
  EligibleVolunteerNgoDTO,
  GovernmentIDType,
  VolunteerApplicationCreateResponse,
  VolunteerConsentType,
  VolunteerExperienceEntry,
  VolunteerOccupation,
  VolunteerOnboardingConfigDTO,
  VolunteerQualificationEntry,
} from '@unitecare/api-client';
import { getSafeUserErrorMessage } from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import {
  DocumentUploadPreview,
  type LocalUploadedDocument,
} from '@/components/volunteers/DocumentUploadPreview';

const STEPS = [
  { id: 1, label: 'Select NGO', icon: Building2 },
  { id: 2, label: 'Personal & Contact', icon: User },
  { id: 3, label: 'Address & Emergency', icon: MapPin },
  { id: 4, label: 'Availability & Skills', icon: Clock },
  { id: 5, label: 'ID & Safeguarding', icon: ShieldCheck },
  { id: 6, label: 'Consents & Submit', icon: FileCheck },
];

const FALLBACK_DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const FALLBACK_SLOTS = [
  'Morning (6 AM - 12 PM)',
  'Afternoon (12 PM - 5 PM)',
  'Evening (5 PM - 9 PM)',
  'Flexible / On-call',
];
const FALLBACK_INTERESTS = [
  'Food and nutrition',
  'Healthcare',
  'Education',
  'Disaster relief',
  'Community outreach',
  'Elderly care',
  'Child welfare',
  'Environmental activities',
  'Logistics and distribution',
  'Administrative support',
  'Digital and technical support',
  'Fundraising support',
];
const FALLBACK_SKILLS = [
  'First aid',
  'Medical assistance',
  'Teaching',
  'Data entry',
  'Driving',
  'Logistics',
  'Communication',
  'Translation',
  'Computer skills',
  'Community outreach',
];
const FALLBACK_WB_DISTRICTS = [
  'Kolkata',
  'Howrah',
  'Hooghly',
  'North 24 Parganas',
  'South 24 Parganas',
  'Nadia',
  'Purba Bardhaman',
  'Paschim Bardhaman',
  'Purba Medinipur',
  'Paschim Medinipur',
  'Darjeeling',
  'Jalpaiguri',
  'Murshidabad',
  'Malda',
  'Bankura',
  'Birbhum',
  'Purulia',
  'Cooch Behar',
  'Alipurduar',
  'Kalimpong',
  'Jhargram',
  'Uttar Dinajpur',
  'Dakshin Dinajpur',
];

function computeAgeFromDob(dobStr: string): number | null {
  if (!dobStr) return null;
  const dob = new Date(`${dobStr}T00:00:00Z`);
  if (Number.isNaN(dob.getTime())) return null;
  const now = new Date();
  let age = now.getUTCFullYear() - dob.getUTCFullYear();
  const mDiff = now.getUTCMonth() - dob.getUTCMonth();
  if (mDiff < 0 || (mDiff === 0 && now.getUTCDate() < dob.getUTCDate())) {
    age -= 1;
  }
  return age;
}

export default function VolunteerApplyPage() {
  const [step, setStep] = useState(1);
  const [config, setConfig] = useState<VolunteerOnboardingConfigDTO | null>(null);
  const [ngos, setNgos] = useState<EligibleVolunteerNgoDTO[]>([]);
  const [ngoSearch, setNgoSearch] = useState('');
  const [loadingNgos, setLoadingNgos] = useState(true);

  // Section 1: NGO & Branch
  const [selectedOrgId, setSelectedOrgId] = useState('');
  const [selectedBranchId, setSelectedBranchId] = useState('');

  // Section 2: Personal Information
  const [fullName, setFullName] = useState('');
  const [dateOfBirth, setDateOfBirth] = useState('');
  const [gender, setGender] = useState('');

  // Section 3: Contact Information
  const [primaryPhone, setPrimaryPhone] = useState('+91');
  const [whatsappSameAsPrimary, setWhatsappSameAsPrimary] = useState(true);
  const [whatsappPhone, setWhatsappPhone] = useState('+91');
  const [email, setEmail] = useState('');

  // Section 4: Residential Address
  const [addressLine, setAddressLine] = useState('');
  const [cityLocality, setCityLocality] = useState('');
  const [district, setDistrict] = useState('Kolkata');
  const [customDistrict, setCustomDistrict] = useState('');
  const [stateName, setStateName] = useState('West Bengal');
  const [pinCode, setPinCode] = useState('');
  const [country, setCountry] = useState('India');

  // Section 5: Emergency Contact
  const [emergencyName, setEmergencyName] = useState('');
  const [emergencyRelation, setEmergencyRelation] = useState('');
  const [emergencyPhone, setEmergencyPhone] = useState('+91');
  const [emergencyAlternate, setEmergencyAlternate] = useState('');

  // Section 6: Availability
  const [availabilityDays, setAvailabilityDays] = useState<string[]>([]);
  const [availabilitySlots, setAvailabilitySlots] = useState<string[]>([]);
  const [preferredHours, setPreferredHours] = useState('');
  const [availabilityNotes, setAvailabilityNotes] = useState('');

  // Section 7 & 8: Areas of Interest, Skills & Qualifications
  const [areasOfInterest, setAreasOfInterest] = useState<string[]>([]);
  const [skills, setSkills] = useState<string[]>([]);
  const [qualifications, setQualifications] = useState<VolunteerQualificationEntry[]>([]);
  const [qualDoc, setQualDoc] = useState<LocalUploadedDocument | null>(null);

  // Section 9 & 10: Occupation & Experience
  const [occupation, setOccupation] = useState<VolunteerOccupation>('student');
  const [occupationDetails, setOccupationDetails] = useState('');
  const [hasPriorExperience, setHasPriorExperience] = useState(false);
  const [experienceEntries, setExperienceEntries] = useState<VolunteerExperienceEntry[]>([]);

  // Section 11: Government Identity Document
  const [govIdType, setGovIdType] = useState<GovernmentIDType>('masked_aadhaar');
  const [govIdNumber, setGovIdNumber] = useState('');
  const [govIdFront, setGovIdFront] = useState<LocalUploadedDocument | null>(null);
  const [govIdBack, setGovIdBack] = useState<LocalUploadedDocument | null>(null);

  // Section 12: Background, Medical Safety & Minor Safeguarding
  const [medicalNotes, setMedicalNotes] = useState('');
  const [medicalConsent, setMedicalConsent] = useState(false);
  const [guardianName, setGuardianName] = useState('');
  const [guardianRelationship, setGuardianRelationship] = useState('');
  const [guardianPhone, setGuardianPhone] = useState('+91');
  const [guardianEmail, setGuardianEmail] = useState('');
  const [guardianDoc, setGuardianDoc] = useState<LocalUploadedDocument | null>(null);

  // Section 13: Versioned Consents
  const [consents, setConsents] = useState<Record<VolunteerConsentType, boolean>>({
    volunteer_declaration: false,
    accuracy_declaration: false,
    privacy_data_consent: false,
    document_processing_consent: false,
    ngo_volunteer_terms: false,
    guardian_consent: false,
  });

  // UI Status
  const [stepError, setStepError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submissionIdempotencyKey, setSubmissionIdempotencyKey] = useState<string | null>(null);
  const [canRetrySubmission, setCanRetrySubmission] = useState(false);
  const [submittedResult, setSubmittedResult] =
    useState<VolunteerApplicationCreateResponse | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);

  useEffect(() => {
    apiClient.volunteers
      .getConfig()
      .then((cfg) => setConfig(cfg))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      setLoadingNgos(true);
      apiClient.volunteers
        .listEligibleNgos({ search: ngoSearch.trim() || undefined, limit: 50 })
        .then((items) => {
          if (active) setNgos(items);
        })
        .catch(() => {
          if (active) setNgos([]);
        })
        .finally(() => {
          if (active) setLoadingNgos(false);
        });
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [ngoSearch]);

  const selectedOrg = useMemo(
    () => ngos.find((n) => n.id === selectedOrgId) ?? null,
    [ngos, selectedOrgId]
  );

  const calculatedAge = useMemo(() => computeAgeFromDob(dateOfBirth), [dateOfBirth]);
  const isMinor = calculatedAge !== null && calculatedAge < 18;
  const effectiveDistrict = district === '__other__' ? customDistrict.trim() : district;

  const daysList = config?.availability_days ?? FALLBACK_DAYS;
  const slotsList = config?.availability_time_slots ?? FALLBACK_SLOTS;
  const interestList = config?.areas_of_interest ?? FALLBACK_INTERESTS;
  const skillList = config?.skills ?? FALLBACK_SKILLS;
  const districtList = config?.west_bengal_districts ?? FALLBACK_WB_DISTRICTS;
  const consentVersion = config?.consent_version ?? '1.0';

  const toggleMulti = (list: string[], value: string, setter: (next: string[]) => void) => {
    if (list.includes(value)) {
      setter(list.filter((v) => v !== value));
    } else {
      setter([...list, value]);
    }
  };

  const validateCurrentStep = (): boolean => {
    setStepError(null);
    if (step === 1) {
      if (!selectedOrgId) {
        setStepError('Please select a verified NGO you wish to volunteer with.');
        return false;
      }
      return true;
    }
    if (step === 2) {
      if (fullName.trim().length < 2) {
        setStepError('Please enter your full legal name.');
        return false;
      }
      if (!dateOfBirth || calculatedAge === null || calculatedAge < 14 || calculatedAge > 110) {
        setStepError('Please enter a valid date of birth (minimum volunteer age is 14).');
        return false;
      }
      if (!/^\+\d{10,15}$/.test(primaryPhone.replace(/[\s-]/g, ''))) {
        setStepError('Primary phone must be in international E.164 format (e.g. +919876543210).');
        return false;
      }
      if (!whatsappSameAsPrimary && !/^\+\d{10,15}$/.test(whatsappPhone.replace(/[\s-]/g, ''))) {
        setStepError('WhatsApp phone must be in international E.164 format (e.g. +919876543210).');
        return false;
      }
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
        setStepError('Please enter a valid email address.');
        return false;
      }
      return true;
    }
    if (step === 3) {
      if (addressLine.trim().length < 3 || cityLocality.trim().length < 2) {
        setStepError('Please enter your residential address and city/locality.');
        return false;
      }
      if (!effectiveDistrict || stateName.trim().length < 2 || pinCode.trim().length < 4) {
        setStepError('Please complete district, state, and PIN code.');
        return false;
      }
      if (emergencyName.trim().length < 2 || emergencyRelation.trim().length < 2) {
        setStepError('Please provide your emergency contact name and relationship.');
        return false;
      }
      if (!/^\+\d{10,15}$/.test(emergencyPhone.replace(/[\s-]/g, ''))) {
        setStepError('Emergency contact phone must be in international E.164 format.');
        return false;
      }
      return true;
    }
    if (step === 4) {
      if (availabilityDays.length === 0 || availabilitySlots.length === 0) {
        setStepError('Please select at least one preferred day and time slot.');
        return false;
      }
      if (areasOfInterest.length === 0) {
        setStepError('Please select at least one area of interest.');
        return false;
      }
      return true;
    }
    if (step === 5) {
      if (medicalNotes.trim() && !medicalConsent) {
        setStepError('Please confirm consent to store optional medical/safety information.');
        return false;
      }
      if (isMinor) {
        if (guardianName.trim().length < 2 || guardianRelationship.trim().length < 2) {
          setStepError('Applicants under 18 must provide guardian name and relationship.');
          return false;
        }
        if (!/^\+\d{10,15}$/.test(guardianPhone.replace(/[\s-]/g, ''))) {
          setStepError('Applicants under 18 must provide a valid guardian mobile number (+...).');
          return false;
        }
      }
      return true;
    }
    if (step === 6) {
      const requiredKeys: VolunteerConsentType[] = [
        'volunteer_declaration',
        'accuracy_declaration',
        'privacy_data_consent',
        'document_processing_consent',
        'ngo_volunteer_terms',
      ];
      if (isMinor) requiredKeys.push('guardian_consent');
      const missing = requiredKeys.filter((k) => !consents[k]);
      if (missing.length > 0) {
        setStepError('Please accept all required declarations and consent agreements before submitting.');
        return false;
      }
      return true;
    }
    return true;
  };

  const handleNext = () => {
    if (!validateCurrentStep()) return;
    if (step < STEPS.length) {
      setStep(step + 1);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleBack = () => {
    setStepError(null);
    if (step > 1) {
      setStep(step - 1);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateCurrentStep() || submitting) return;

    setSubmitting(true);
    setStepError(null);
    try {
      const supportingDocs = [];
      if (qualDoc) {
        supportingDocs.push({
          category: 'qualification' as const,
          title: 'Qualification Document',
          file_name: qualDoc.fileName,
          mime_type: qualDoc.mimeType,
          content_base64: qualDoc.base64Content,
        });
      }
      if (guardianDoc) {
        supportingDocs.push({
          category: 'guardian_consent' as const,
          title: 'Guardian Consent Form',
          file_name: guardianDoc.fileName,
          mime_type: guardianDoc.mimeType,
          content_base64: guardianDoc.base64Content,
        });
      }

      const consentPayload = (Object.entries(consents) as [VolunteerConsentType, boolean][])
        .filter(([, accepted]) => accepted)
        .map(([consent_type, accepted]) => ({
          consent_type,
          agreement_version: consentVersion,
          accepted,
        }));

      const retryKey =
        submissionIdempotencyKey ??
        (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : `vol-apply-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
      setSubmissionIdempotencyKey(retryKey);
      setCanRetrySubmission(false);

      const res = await apiClient.volunteers.createApplication({
        organization_id: selectedOrgId,
        branch_id: selectedBranchId || null,
        full_name: fullName.trim(),
        date_of_birth: dateOfBirth,
        gender: gender.trim() || null,
        primary_phone: primaryPhone.replace(/[\s-]/g, ''),
        whatsapp_same_as_primary: whatsappSameAsPrimary,
        whatsapp_phone: whatsappSameAsPrimary
          ? primaryPhone.replace(/[\s-]/g, '')
          : whatsappPhone.replace(/[\s-]/g, ''),
        email: email.trim(),
        address_line: addressLine.trim(),
        city_locality: cityLocality.trim(),
        district: effectiveDistrict,
        state: stateName.trim(),
        pin_code: pinCode.trim(),
        country: country.trim(),
        emergency_contact_name: emergencyName.trim(),
        emergency_contact_relationship: emergencyRelation.trim(),
        emergency_contact_phone: emergencyPhone.replace(/[\s-]/g, ''),
        emergency_contact_alternate: emergencyAlternate.trim() || null,
        availability_days: availabilityDays,
        availability_time_slots: availabilitySlots,
        preferred_hours_per_week: preferredHours ? Number(preferredHours) : null,
        availability_notes: availabilityNotes.trim() || null,
        areas_of_interest: areasOfInterest,
        skills,
        qualifications: qualifications.filter((q) => q.title.trim().length >= 2),
        occupation,
        occupation_details: occupationDetails.trim() || null,
        has_prior_experience: hasPriorExperience,
        experience_entries: hasPriorExperience ? experienceEntries : [],
        government_id: govIdFront
          ? {
              document_type: govIdType,
              document_number: govIdNumber.trim() || null,
              front_file_name: govIdFront.fileName,
              front_mime_type: govIdFront.mimeType,
              front_content_base64: govIdFront.base64Content,
              back_file_name: govIdBack?.fileName || null,
              back_mime_type: govIdBack?.mimeType || null,
              back_content_base64: govIdBack?.base64Content || null,
            }
          : null,
        supporting_documents: supportingDocs,
        medical_safety_notes: medicalNotes.trim() || null,
        medical_info_consent_given: medicalConsent,
        guardian_name: isMinor ? guardianName.trim() : null,
        guardian_relationship: isMinor ? guardianRelationship.trim() : null,
        guardian_phone: isMinor ? guardianPhone.replace(/[\s-]/g, '') : null,
        guardian_email: isMinor && guardianEmail.trim() ? guardianEmail.trim() : null,
        consents: consentPayload,
        save_as_draft: false,
      }, retryKey);

      setSubmittedResult(res);
      setSubmissionIdempotencyKey(null);
      setCanRetrySubmission(false);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      const transientFailure = typeof status !== 'number' || status >= 500;
      setCanRetrySubmission(transientFailure);
      if (!transientFailure) {
        setSubmissionIdempotencyKey(null);
      }
      setStepError(
        getSafeUserErrorMessage(
          err,
          'Unable to submit your volunteer application. Please verify your entries and try again.'
        )
      );
    } finally {
      setSubmitting(false);
    }
  };

  if (submittedResult) {
    const app = submittedResult.application;
    return (
      <div className="max-w-2xl mx-auto px-4 py-12">
        <div className="bg-white rounded-2xl border border-emerald-200 shadow-lg overflow-hidden">
          <div className="bg-emerald-50 border-b border-emerald-100 p-6 text-center space-y-2">
            <div className="w-14 h-14 rounded-2xl bg-emerald-100 text-emerald-700 flex items-center justify-center mx-auto">
              <CheckCircle2 className="w-8 h-8" />
            </div>
            <h1 className="text-2xl font-extrabold text-slate-900">
              Volunteer Application Submitted!
            </h1>
            <p className="text-sm text-slate-600">
              Your application to <strong>{app.organization_name}</strong> has been received for NGO review.
            </p>
          </div>

          <div className="p-6 space-y-5 text-sm">
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 flex items-center justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Application Reference Code
                </p>
                <p className="text-xl font-mono font-extrabold text-teal-700 mt-0.5">
                  {app.application_code}
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard?.writeText(app.application_code);
                  setCopiedCode(true);
                  setTimeout(() => setCopiedCode(false), 2000);
                }}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700"
              >
                {copiedCode ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
                {copiedCode ? 'Copied' : 'Copy Code'}
              </button>
            </div>

            {submittedResult.existing_account_reused && (
              <div className="rounded-xl bg-sky-50 border border-sky-200 p-3.5 text-xs text-sky-900">
                Your application was linked to your existing UniteCare mobile identity ({app.primary_phone}) without creating a duplicate account.
              </div>
            )}

            <div className="space-y-2 text-xs text-slate-600 leading-relaxed">
              <p>
                <strong>Next steps:</strong>
              </p>
              <ol className="list-decimal list-inside space-y-1">
                <li>The NGO administrator will review your profile and uploaded verification documents.</li>
                <li>If additional details are needed, you can update and resubmit directly from the status page.</li>
                <li>Once approved, sign in on the UniteCare Android app with <strong>{app.primary_phone}</strong> via mobile OTP to access your NGO Member ID and assignments.</li>
              </ol>
            </div>

            <div className="pt-2 flex flex-col sm:flex-row gap-3">
              <Link
                href={`/volunteer/status?code=${encodeURIComponent(app.application_code)}&phone=${encodeURIComponent(app.primary_phone)}`}
                className="flex-1 inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-sm"
              >
                Track Application Status
                <ArrowRight className="w-4 h-4" />
              </Link>
              <Link
                href="/"
                className="inline-flex items-center justify-center px-5 py-3 rounded-xl border border-slate-300 hover:bg-slate-50 text-slate-700 font-semibold text-sm"
              >
                Return Home
              </Link>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 sm:py-12">
      {/* Header */}
      <div className="mb-8 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
            Volunteer Onboarding
          </span>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-2">
            Apply as a Volunteer
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Join a verified UniteCare NGO. No email-and-password signup required — your mobile number connects directly to the Android app once approved.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs font-semibold">
          <Link href="/volunteer/status" className="text-teal-700 hover:underline">
            Track Existing Application
          </Link>
          <span className="text-slate-300">|</span>
          <Link href="/volunteer/invite" className="text-emerald-700 hover:underline">
            Have an Invite Code?
          </Link>
        </div>
      </div>

      {/* Stepper */}
      <nav aria-label="Volunteer Application Progress" className="mb-8">
        <ol className="grid grid-cols-2 sm:grid-cols-6 gap-2">
          {STEPS.map((s) => {
            const Icon = s.icon;
            const active = s.id === step;
            const done = s.id < step;
            return (
              <li
                key={s.id}
                className={`rounded-xl border px-3 py-2.5 flex items-center gap-2 text-xs font-semibold transition-colors ${
                  active
                    ? 'bg-teal-600 text-white border-teal-600 shadow-sm'
                    : done
                      ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                      : 'bg-white text-slate-500 border-slate-200'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">
                  {s.id}. {s.label}
                </span>
              </li>
            );
          })}
        </ol>
      </nav>

      {/* Main Form Card */}
      <form
        onSubmit={handleSubmit}
        className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 space-y-6"
      >
        {stepError && (
          <div
            role="alert"
            className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex items-start justify-between gap-3 text-sm text-rose-800"
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="w-5 h-5 shrink-0 text-rose-600 mt-0.5" />
              <div className="space-y-1">
                <p>{stepError}</p>
                {canRetrySubmission && (
                  <p className="text-xs text-rose-700">
                    Your entered details and selected documents are preserved. You can safely retry submission without creating a duplicate application.
                  </p>
                )}
              </div>
            </div>
            {canRetrySubmission && step === 6 && (
              <button
                type="submit"
                disabled={submitting}
                className="shrink-0 rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-60"
              >
                {submitting ? 'Retrying...' : 'Retry Submission'}
              </button>
            )}
          </div>
        )}

        {/* STEP 1: Select Verified NGO & Branch */}
        {step === 1 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-lg font-bold text-slate-900">1. Select Verified NGO</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Only Platform-verified, active NGOs are eligible to receive volunteer applications.
              </p>
            </div>

            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
              <input
                type="text"
                value={ngoSearch}
                onChange={(e) => setNgoSearch(e.target.value)}
                placeholder="Search verified NGOs by name, city, or service area (e.g. Kolkata, Howrah)..."
                className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-300 text-sm focus:ring-2 focus:ring-teal-500 focus:border-teal-500 outline-none"
              />
            </div>

            {loadingNgos ? (
              <div className="py-10 flex items-center justify-center gap-2 text-sm text-slate-500">
                <Loader2 className="w-5 h-5 animate-spin text-teal-600" />
                <span>Loading verified NGOs...</span>
              </div>
            ) : ngos.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-600">
                No verified active NGOs matched your search. Try clearing the search filter.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-96 overflow-y-auto pr-1">
                {ngos.map((org) => {
                  const isSelected = org.id === selectedOrgId;
                  return (
                    <button
                      key={org.id}
                      type="button"
                      onClick={() => {
                        setSelectedOrgId(org.id);
                        setSelectedBranchId(org.branches[0]?.id ?? '');
                      }}
                      className={`text-left rounded-xl border p-4 transition-all ${
                        isSelected
                          ? 'border-teal-600 bg-teal-50/60 ring-2 ring-teal-500/30'
                          : 'border-slate-200 hover:border-teal-300 bg-white'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="font-bold text-slate-900 text-sm">
                          {org.display_name || org.name}
                        </h3>
                        <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 shrink-0">
                          Verified
                        </span>
                      </div>
                      {org.description && (
                        <p className="text-xs text-slate-600 mt-1 line-clamp-2">{org.description}</p>
                      )}
                      <p className="text-xs text-slate-500 mt-2">
                        {[org.city, org.state_province].filter(Boolean).join(', ') || 'West Bengal, India'}
                        {org.operating_areas ? ` • ${org.operating_areas}` : ''}
                      </p>
                    </button>
                  );
                })}
              </div>
            )}

            {selectedOrg && selectedOrg.branches.length > 0 && (
              <div className="pt-2">
                <label className="block text-sm font-semibold text-slate-800 mb-1.5">
                  Preferred Branch / Service Unit (Optional)
                </label>
                <select
                  value={selectedBranchId}
                  onChange={(e) => setSelectedBranchId(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm bg-white"
                >
                  <option value="">Organization HQ / Any Active Branch</option>
                  {selectedOrg.branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} {b.is_headquarters ? '(HQ)' : ''} {b.city ? `— ${b.city}` : ''}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
        )}

        {/* STEP 2: Personal & Contact Information */}
        {step === 2 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-bold text-slate-900">2. Personal &amp; Contact Information</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Your age is automatically calculated from your date of birth. Your primary mobile number will be used for OTP login on Android.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="sm:col-span-2">
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Full Legal Name <span className="text-rose-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="As shown on your government ID"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Date of Birth <span className="text-rose-600">*</span>
                </label>
                <input
                  type="date"
                  required
                  value={dateOfBirth}
                  onChange={(e) => setDateOfBirth(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
                {calculatedAge !== null && (
                  <p className="text-xs text-slate-600 mt-1">
                    Calculated Age: <strong>{calculatedAge} years</strong>
                    {isMinor && (
                      <span className="ml-2 text-amber-700 font-semibold">
                        (Under 18 — Guardian consent required in Step 5)
                      </span>
                    )}
                  </p>
                )}
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Gender (Optional)
                </label>
                <select
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm bg-white"
                >
                  <option value="">Prefer not to specify</option>
                  <option value="female">Female</option>
                  <option value="male">Male</option>
                  <option value="non_binary">Non-binary</option>
                  <option value="other">Other</option>
                </select>
              </div>
            </div>

            <hr className="border-slate-200" />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Primary Mobile Phone (E.164) <span className="text-rose-600">*</span>
                </label>
                <input
                  type="tel"
                  required
                  value={primaryPhone}
                  onChange={(e) => setPrimaryPhone(e.target.value)}
                  placeholder="+919876543210"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Email Address <span className="text-rose-600">*</span>
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="volunteer@example.org"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div className="sm:col-span-2">
                <label className="inline-flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={whatsappSameAsPrimary}
                    onChange={(e) => setWhatsappSameAsPrimary(e.target.checked)}
                    className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                  />
                  <span>WhatsApp number is the same as my primary phone number</span>
                </label>
              </div>

              {!whatsappSameAsPrimary && (
                <div className="sm:col-span-2">
                  <label className="block text-sm font-semibold text-slate-800 mb-1">
                    WhatsApp Number (E.164) <span className="text-rose-600">*</span>
                  </label>
                  <input
                    type="tel"
                    required
                    value={whatsappPhone}
                    onChange={(e) => setWhatsappPhone(e.target.value)}
                    placeholder="+919876543211"
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
              )}
            </div>
          </div>
        )}

        {/* STEP 3: Residential Address & Emergency Contact */}
        {step === 3 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-bold text-slate-900">3. Residential Address &amp; Emergency Contact</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Supports all districts across West Bengal, India, and future regions. Emergency contacts are stored as protected sensitive data.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="sm:col-span-2">
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Address Line <span className="text-rose-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={addressLine}
                  onChange={(e) => setAddressLine(e.target.value)}
                  placeholder="House/Flat No., Street, Landmark"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  City / Locality <span className="text-rose-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={cityLocality}
                  onChange={(e) => setCityLocality(e.target.value)}
                  placeholder="e.g. Salt Lake, Siliguri, Durgapur"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  District <span className="text-rose-600">*</span>
                </label>
                <select
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm bg-white"
                >
                  {districtList.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                  <option value="__other__">Other District (Outside West Bengal)</option>
                </select>
                {district === '__other__' && (
                  <input
                    type="text"
                    required
                    value={customDistrict}
                    onChange={(e) => setCustomDistrict(e.target.value)}
                    placeholder="Enter your district name"
                    className="w-full mt-2 rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                  />
                )}
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  State <span className="text-rose-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={stateName}
                  onChange={(e) => setStateName(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  PIN Code <span className="text-rose-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={pinCode}
                  onChange={(e) => setPinCode(e.target.value)}
                  placeholder="700001"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Country <span className="text-rose-600">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={country}
                  onChange={(e) => setCountry(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>

            <hr className="border-slate-200" />

            <div className="space-y-3">
              <h3 className="text-sm font-bold text-slate-900">Emergency Contact</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-semibold text-slate-800 mb-1">
                    Contact Name <span className="text-rose-600">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={emergencyName}
                    onChange={(e) => setEmergencyName(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-semibold text-slate-800 mb-1">
                    Relationship <span className="text-rose-600">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={emergencyRelation}
                    onChange={(e) => setEmergencyRelation(e.target.value)}
                    placeholder="e.g. Parent, Spouse, Sibling"
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-semibold text-slate-800 mb-1">
                    Emergency Mobile (E.164) <span className="text-rose-600">*</span>
                  </label>
                  <input
                    type="tel"
                    required
                    value={emergencyPhone}
                    onChange={(e) => setEmergencyPhone(e.target.value)}
                    placeholder="+919876543219"
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-semibold text-slate-800 mb-1">
                    Alternate Contact (Optional)
                  </label>
                  <input
                    type="text"
                    value={emergencyAlternate}
                    onChange={(e) => setEmergencyAlternate(e.target.value)}
                    placeholder="Alternate phone or email"
                    className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                  />
                </div>
              </div>
            </div>
          </div>
        )}

        {/* STEP 4: Availability, Interests, Skills, Occupation & Experience */}
        {step === 4 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                4. Availability, Interests, Skills &amp; Experience
              </h2>
            </div>

            {/* Availability Days */}
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-slate-800">
                Preferred Days of the Week <span className="text-rose-600">*</span>
              </label>
              <div className="flex flex-wrap gap-2">
                {daysList.map((day) => {
                  const selected = availabilityDays.includes(day);
                  return (
                    <button
                      key={day}
                      type="button"
                      onClick={() => toggleMulti(availabilityDays, day, setAvailabilityDays)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                        selected
                          ? 'bg-teal-600 text-white border-teal-600'
                          : 'bg-white text-slate-700 border-slate-300 hover:border-teal-400'
                      }`}
                    >
                      {day}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Availability Time Slots */}
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-slate-800">
                Preferred Time Slots <span className="text-rose-600">*</span>
              </label>
              <div className="flex flex-wrap gap-2">
                {slotsList.map((slot) => {
                  const selected = availabilitySlots.includes(slot);
                  return (
                    <button
                      key={slot}
                      type="button"
                      onClick={() => toggleMulti(availabilitySlots, slot, setAvailabilitySlots)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                        selected
                          ? 'bg-teal-600 text-white border-teal-600'
                          : 'bg-white text-slate-700 border-slate-300 hover:border-teal-400'
                      }`}
                    >
                      {slot}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Preferred Hours / Week (Optional)
                </label>
                <input
                  type="number"
                  min={1}
                  max={80}
                  value={preferredHours}
                  onChange={(e) => setPreferredHours(e.target.value)}
                  placeholder="e.g. 8"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Availability Notes (Optional)
                </label>
                <input
                  type="text"
                  value={availabilityNotes}
                  onChange={(e) => setAvailabilityNotes(e.target.value)}
                  placeholder="e.g. Available during emergency flood alerts"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                />
              </div>
            </div>

            {/* Areas of Interest */}
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-slate-800">
                Areas of Interest <span className="text-rose-600">*</span>
              </label>
              <div className="flex flex-wrap gap-2">
                {interestList.map((item) => {
                  const selected = areasOfInterest.includes(item);
                  return (
                    <button
                      key={item}
                      type="button"
                      onClick={() => toggleMulti(areasOfInterest, item, setAreasOfInterest)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                        selected
                          ? 'bg-emerald-600 text-white border-emerald-600'
                          : 'bg-white text-slate-700 border-slate-300 hover:border-emerald-400'
                      }`}
                    >
                      {item}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Skills */}
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-slate-800">Skills</label>
              <div className="flex flex-wrap gap-2">
                {skillList.map((skill) => {
                  const selected = skills.includes(skill);
                  return (
                    <button
                      key={skill}
                      type="button"
                      onClick={() => toggleMulti(skills, skill, setSkills)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                        selected
                          ? 'bg-sky-600 text-white border-sky-600'
                          : 'bg-white text-slate-700 border-slate-300 hover:border-sky-400'
                      }`}
                    >
                      {skill}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Qualifications */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <label className="text-sm font-semibold text-slate-800">
                  Qualifications &amp; Certifications (Optional)
                </label>
                <button
                  type="button"
                  onClick={() =>
                    setQualifications([...qualifications, { title: '', institution: '', year: '' }])
                  }
                  className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-900"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Qualification
                </button>
              </div>
              {qualifications.map((q, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-1 sm:grid-cols-3 gap-2 p-3 rounded-xl bg-slate-50 border border-slate-200"
                >
                  <input
                    type="text"
                    value={q.title}
                    onChange={(e) => {
                      const next = [...qualifications];
                      next[idx] = { ...q, title: e.target.value };
                      setQualifications(next);
                    }}
                    placeholder="Certificate / Degree title"
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                  />
                  <input
                    type="text"
                    value={q.institution || ''}
                    onChange={(e) => {
                      const next = [...qualifications];
                      next[idx] = { ...q, institution: e.target.value };
                      setQualifications(next);
                    }}
                    placeholder="Institution"
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                  />
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={q.year || ''}
                      onChange={(e) => {
                        const next = [...qualifications];
                        next[idx] = { ...q, year: e.target.value };
                        setQualifications(next);
                      }}
                      placeholder="Year"
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                    />
                    <button
                      type="button"
                      onClick={() => setQualifications(qualifications.filter((_, i) => i !== idx))}
                      className="p-1.5 text-rose-600 hover:bg-rose-50 rounded-lg"
                      aria-label="Remove qualification"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))}
              <DocumentUploadPreview
                label="Supporting Qualification Certificate (Optional)"
                value={qualDoc}
                onChange={setQualDoc}
              />
            </div>

            {/* Occupation & Experience */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Occupation <span className="text-rose-600">*</span>
                </label>
                <select
                  value={occupation}
                  onChange={(e) => setOccupation(e.target.value as VolunteerOccupation)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm bg-white"
                >
                  <option value="student">Student</option>
                  <option value="employed">Employed</option>
                  <option value="self_employed">Self-employed</option>
                  <option value="unemployed">Unemployed</option>
                  <option value="retired">Retired</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Additional Occupation Details (Optional)
                </label>
                <input
                  type="text"
                  value={occupationDetails}
                  onChange={(e) => setOccupationDetails(e.target.value)}
                  placeholder="Field of study or profession (no employer required)"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>

            <div className="space-y-3">
              <label className="inline-flex items-center gap-2 text-sm font-semibold text-slate-800 cursor-pointer">
                <input
                  type="checkbox"
                  checked={hasPriorExperience}
                  onChange={(e) => {
                    setHasPriorExperience(e.target.checked);
                    if (e.target.checked && experienceEntries.length === 0) {
                      setExperienceEntries([
                        { organization_name: '', duration: '', role: '', responsibilities: '' },
                      ]);
                    }
                  }}
                  className="rounded border-slate-300 text-teal-600"
                />
                <span>I have previous volunteering experience</span>
              </label>

              {hasPriorExperience &&
                experienceEntries.map((exp, idx) => (
                  <div
                    key={idx}
                    className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2"
                  >
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      <input
                        type="text"
                        value={exp.organization_name || ''}
                        onChange={(e) => {
                          const next = [...experienceEntries];
                          next[idx] = { ...exp, organization_name: e.target.value };
                          setExperienceEntries(next);
                        }}
                        placeholder="Organization Name"
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                      />
                      <input
                        type="text"
                        value={exp.role || ''}
                        onChange={(e) => {
                          const next = [...experienceEntries];
                          next[idx] = { ...exp, role: e.target.value };
                          setExperienceEntries(next);
                        }}
                        placeholder="Role"
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                      />
                      <input
                        type="text"
                        value={exp.duration || ''}
                        onChange={(e) => {
                          const next = [...experienceEntries];
                          next[idx] = { ...exp, duration: e.target.value };
                          setExperienceEntries(next);
                        }}
                        placeholder="Duration (e.g. 6 months)"
                        className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                      />
                    </div>
                    <textarea
                      rows={2}
                      value={exp.responsibilities || ''}
                      onChange={(e) => {
                        const next = [...experienceEntries];
                        next[idx] = { ...exp, responsibilities: e.target.value };
                        setExperienceEntries(next);
                      }}
                      placeholder="Key responsibilities and relevant experience"
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs bg-white"
                    />
                  </div>
                ))}
            </div>
          </div>
        )}

        {/* STEP 5: Government ID & Background/Safeguarding */}
        {step === 5 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                5. Identity Verification &amp; Safeguarding
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Government ID documents are encrypted at rest and never exposed through public URLs. Only masked numbers are retained.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Government ID Document Type
                </label>
                <select
                  value={govIdType}
                  onChange={(e) => setGovIdType(e.target.value as GovernmentIDType)}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm bg-white"
                >
                  <option value="masked_aadhaar">Masked Aadhaar</option>
                  <option value="voter_id">Voter ID</option>
                  <option value="pan_card">PAN Card</option>
                  <option value="driving_license">Driving License</option>
                  <option value="passport">Passport</option>
                  <option value="other_govt_id">Other Government ID</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-semibold text-slate-800 mb-1">
                  Document Number (Optional — stored masked &amp; hashed)
                </label>
                <input
                  type="text"
                  value={govIdNumber}
                  onChange={(e) => setGovIdNumber(e.target.value)}
                  placeholder="Last 4 digits or ID reference"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <DocumentUploadPreview
                label="Government ID — Front Side"
                value={govIdFront}
                onChange={setGovIdFront}
              />
              <DocumentUploadPreview
                label="Government ID — Back Side (Optional)"
                value={govIdBack}
                onChange={setGovIdBack}
              />
            </div>

            <hr className="border-slate-200" />

            {/* Optional Medical Safety Info */}
            <div className="space-y-2">
              <label className="block text-sm font-semibold text-slate-800">
                Relevant Medical or Safety Information (Optional &amp; Restricted)
              </label>
              <textarea
                rows={2}
                value={medicalNotes}
                onChange={(e) => setMedicalNotes(e.target.value)}
                placeholder="Only share allergies, emergency conditions, or physical safety needs relevant to safe fieldwork."
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
              />
              {medicalNotes.trim() && (
                <label className="inline-flex items-start gap-2 text-xs text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={medicalConsent}
                    onChange={(e) => setMedicalConsent(e.target.checked)}
                    className="mt-0.5 rounded border-slate-300 text-teal-600"
                  />
                  <span>
                    I explicitly consent to UniteCare and the selected NGO storing this restricted safety information solely for volunteer field safety.
                  </span>
                </label>
              )}
            </div>

            {/* Minor Safeguarding & Guardian Consent */}
            {isMinor && (
              <div className="rounded-xl border border-amber-300 bg-amber-50 p-5 space-y-4">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
                  <div>
                    <h3 className="text-sm font-bold text-amber-950">
                      Under-18 Safeguarding &amp; Guardian Consent Required
                    </h3>
                    <p className="text-xs text-amber-900 mt-0.5">
                      {config?.safeguarding_policy?.note ||
                        'Applicants under 18 require verified parent/guardian contact details and signed consent, and are restricted from hazardous deployments.'}
                    </p>
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input
                    type="text"
                    required
                    value={guardianName}
                    onChange={(e) => setGuardianName(e.target.value)}
                    placeholder="Parent / Guardian Full Name *"
                    className="rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-sm"
                  />
                  <input
                    type="text"
                    required
                    value={guardianRelationship}
                    onChange={(e) => setGuardianRelationship(e.target.value)}
                    placeholder="Relationship (e.g. Mother, Father) *"
                    className="rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-sm"
                  />
                  <input
                    type="tel"
                    required
                    value={guardianPhone}
                    onChange={(e) => setGuardianPhone(e.target.value)}
                    placeholder="Guardian Mobile (+91...) *"
                    className="rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-sm"
                  />
                  <input
                    type="email"
                    value={guardianEmail}
                    onChange={(e) => setGuardianEmail(e.target.value)}
                    placeholder="Guardian Email (Optional)"
                    className="rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-sm"
                  />
                </div>
                <DocumentUploadPreview
                  label="Signed Guardian Consent Document (Optional upload)"
                  value={guardianDoc}
                  onChange={setGuardianDoc}
                />
              </div>
            )}
          </div>
        )}

        {/* STEP 6: Consents & Review */}
        {step === 6 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                6. Consents, Declarations &amp; Final Review
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Consent records are stored with agreement version ({consentVersion}) and timestamp for compliance auditability.
              </p>
            </div>

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <span className="text-slate-500 block">Selected NGO</span>
                <strong className="text-slate-900">
                  {selectedOrg?.display_name || selectedOrg?.name}
                </strong>
              </div>
              <div>
                <span className="text-slate-500 block">Applicant Name &amp; Age</span>
                <strong className="text-slate-900">
                  {fullName} ({calculatedAge} yrs)
                </strong>
              </div>
              <div>
                <span className="text-slate-500 block">Primary Mobile &amp; Email</span>
                <strong className="text-slate-900">
                  {primaryPhone} • {email}
                </strong>
              </div>
              <div>
                <span className="text-slate-500 block">Location</span>
                <strong className="text-slate-900">
                  {cityLocality}, {effectiveDistrict}, {stateName} ({pinCode})
                </strong>
              </div>
            </div>

            <div className="space-y-3">
              {(
                [
                  [
                    'volunteer_declaration',
                    'Volunteer Application Declaration: I am voluntarily applying to serve with the selected NGO and understand my membership becomes active only after NGO approval.',
                  ],
                  [
                    'accuracy_declaration',
                    'Accuracy of Information: I confirm all personal, contact, skill, and identity information submitted is true and accurate.',
                  ],
                  [
                    'privacy_data_consent',
                    'Privacy & Personal Data Consent: I consent to UniteCare processing my personal and emergency contact details strictly for volunteer coordination and safety.',
                  ],
                  [
                    'document_processing_consent',
                    'Document Processing Consent: I consent to encrypted storage and authorized NGO reviewer inspection of my uploaded identity and qualification documents.',
                  ],
                  [
                    'ngo_volunteer_terms',
                    'NGO Volunteer Terms & Single Active Primary NGO Policy: I understand I may hold only one active primary NGO volunteer membership at a time.',
                  ],
                ] as [VolunteerConsentType, string][]
              ).map(([key, text]) => (
                <label
                  key={key}
                  className="flex items-start gap-3 p-3.5 rounded-xl border border-slate-200 hover:bg-slate-50 cursor-pointer text-xs text-slate-700"
                >
                  <input
                    type="checkbox"
                    checked={consents[key]}
                    onChange={(e) =>
                      setConsents((prev) => ({ ...prev, [key]: e.target.checked }))
                    }
                    className="mt-0.5 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                  />
                  <span>{text}</span>
                </label>
              ))}

              {isMinor && (
                <label className="flex items-start gap-3 p-3.5 rounded-xl border border-amber-300 bg-amber-50 cursor-pointer text-xs text-amber-950 font-medium">
                  <input
                    type="checkbox"
                    checked={consents.guardian_consent}
                    onChange={(e) =>
                      setConsents((prev) => ({
                        ...prev,
                        guardian_consent: e.target.checked,
                      }))
                    }
                    className="mt-0.5 rounded border-amber-400 text-amber-600"
                  />
                  <span>
                    Guardian Consent Declaration (Required for Under-18): My parent/legal guardian ({guardianName}) has reviewed and consented to this volunteer application.
                  </span>
                </label>
              )}
            </div>
          </div>
        )}

        {/* Navigation Footer */}
        <div className="pt-4 border-t border-slate-200 flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={handleBack}
            disabled={step === 1 || submitting}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-slate-300 text-slate-700 hover:bg-slate-50 text-sm font-semibold disabled:opacity-40"
          >
            <ArrowLeft className="w-4 h-4" />
            Previous
          </button>

          {step < STEPS.length ? (
            <button
              type="button"
              onClick={handleNext}
              className="inline-flex items-center gap-1.5 px-6 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white text-sm font-bold shadow-sm"
            >
              Continue
              <ArrowRight className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 px-7 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-bold shadow-sm disabled:opacity-60"
            >
              {submitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Submitting Application...
                </>
              ) : (
                <>
                  Submit Volunteer Application
                  <CheckCircle2 className="w-4 h-4" />
                </>
              )}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
