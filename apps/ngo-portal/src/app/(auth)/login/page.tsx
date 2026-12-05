'use client';

import React, { useState, useEffect, useRef, Suspense } from 'react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useLanguage } from '@/context/LanguageContext';
import { useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import {
  NETWORK_FAILURE_MESSAGE,
  SERVICE_UNAVAILABLE_MESSAGE,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';
import {
  determinePostLoginRedirect,
  type NgoLoginCategory,
} from '@/lib/route-policy';
import {
  ShieldCheck,
  Lock,
  Mail,
  Phone,
  KeyRound,
  Eye,
  EyeOff,
  AlertCircle,
  CheckCircle2,
  Loader2,
  ArrowRight,
  ArrowLeft,
  Building2,
  ClipboardCheck,
  Briefcase,
  Compass,
  HeartHandshake,
  RefreshCw,
} from 'lucide-react';

type AuthMethodKind = 'email_password' | 'mobile_otp';

interface NgoAccountCategoryOption {
  id: NgoLoginCategory;
  title: string;
  shortSubtitle: string;
  authMethod: AuthMethodKind;
  authBadge: string;
  instructions: string;
  emailPlaceholder?: string;
  icon: React.ComponentType<{ className?: string }>;
}

/**
 * Approved NGO-member login categories mapped strictly to existing UniteCare RoleCodes.
 * Platform Administrator is intentionally excluded (it uses its own dedicated portal).
 */
const NGO_ACCOUNT_CATEGORIES: readonly NgoAccountCategoryOption[] = [
  {
    id: 'ngo_admin',
    title: 'NGO Administrator',
    shortSubtitle: 'Owner, HQ Admin, Branch Admin, or NGO Applicant',
    authMethod: 'email_password',
    authBadge: 'Email & Password',
    instructions:
      'Sign in with your registered NGO administrator or onboarding applicant email and password.',
    emailPlaceholder: 'admin@example-ngo.org',
    icon: Building2,
  },
  {
    id: 'needs_officer',
    title: 'Needs Officer',
    shortSubtitle: 'Community need review, drafts & approvals',
    authMethod: 'email_password',
    authBadge: 'Email & Password',
    instructions:
      'Sign in with the email address and password from your approved Needs Officer account to open the Needs Officer Workspace.',
    emailPlaceholder: 'officer@example-ngo.org',
    icon: ClipboardCheck,
  },
  {
    id: 'operations_finance',
    title: 'Operations & Finance Manager',
    shortSubtitle: 'Department Operations or Finance Manager',
    authMethod: 'email_password',
    authBadge: 'Email & Password',
    instructions:
      'Sign in with your approved Operations Manager or Finance Manager email and password.',
    emailPlaceholder: 'operations@example-ngo.org',
    icon: Briefcase,
  },
  {
    id: 'field_coordinator',
    title: 'Field Coordinator',
    shortSubtitle: 'NGO field coordination & assessment teams',
    authMethod: 'email_password',
    authBadge: 'Email & Password',
    instructions:
      'Sign in with your approved NGO Field Coordinator email address and password.',
    emailPlaceholder: 'coordinator@example-ngo.org',
    icon: Compass,
  },
  {
    id: 'volunteer_field_worker',
    title: 'NGO Volunteer / Field Worker',
    shortSubtitle: 'Approved NGO volunteers & field workers',
    authMethod: 'mobile_otp',
    authBadge: 'Mobile Number + OTP',
    instructions:
      'Sign in with the registered international mobile number linked to your approved NGO volunteer or field worker membership.',
    icon: HeartHandshake,
  },
] as const;

function parseCategoryParam(raw: string | null): NgoLoginCategory | null {
  if (!raw) return null;
  const normalized = raw.trim().toLowerCase();
  switch (normalized) {
    case 'ngo_admin':
    case 'ngo_owner':
    case 'ngo_hq_admin':
    case 'branch_admin':
      return 'ngo_admin';
    case 'needs_officer':
      return 'needs_officer';
    case 'operations_finance':
    case 'department_operations_manager':
    case 'finance_manager':
      return 'operations_finance';
    case 'field_coordinator':
      return 'field_coordinator';
    case 'volunteer':
    case 'volunteer_field_worker':
    case 'field_worker':
    case 'ngo_volunteer':
    case 'ngo_field_worker':
      return 'volunteer_field_worker';
    default:
      return null;
  }
}

function extractRetryAfterSeconds(err: any, fallback = 30): number {
  const msg = String(err?.userMessage || err?.message || '');
  const match = msg.match(/(\d+)\s*seconds?/i);
  if (match) {
    const parsed = Number.parseInt(match[1], 10);
    if (!Number.isNaN(parsed) && parsed > 0) {
      return parsed;
    }
  }
  return fallback;
}

function maskPhoneForDisplay(phone: string): string {
  const cleaned = phone.trim();
  if (cleaned.length <= 6) return cleaned;
  return `${cleaned.slice(0, 4)}••••${cleaned.slice(-4)}`;
}

function LoginFormContent() {
  const { locale, t } = useLanguage();
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectParam = searchParams.get('redirect');
  const categoryParam = searchParams.get('category') || searchParams.get('role');

  const {
    refreshSession,
    organization,
    dashboard,
    applications,
    isAuthenticated,
    isApprovedNgoUser,
    isPendingActivation,
    isApplicant,
    isSuspendedOrDeactivated,
    isLoading: isAuthLoading,
  } = useAuth();

  const initialCategory = parseCategoryParam(categoryParam) ?? 'ngo_admin';
  const [selectedCategory, setSelectedCategory] = useState<NgoLoginCategory>(initialCategory);

  // Email + Password state
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Mobile + OTP state
  const [mobileNumber, setMobileNumber] = useState('');
  const [otpStep, setOtpStep] = useState<'request' | 'verify'>('request');
  const [otpChallengeId, setOtpChallengeId] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState('');
  const [otpCooldown, setOtpCooldown] = useState(0);
  const [otpInfoMessage, setOtpInfoMessage] = useState<string | null>(null);

  // Shared UI state
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectorContainerRef = useRef<HTMLDivElement | null>(null);
  const radioButtonRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const activeCategory =
    NGO_ACCOUNT_CATEGORIES.find((cat) => cat.id === selectedCategory) ??
    NGO_ACCOUNT_CATEGORIES[0];

  // Sync URL query param if it changes dynamically
  useEffect(() => {
    const parsed = parseCategoryParam(categoryParam);
    if (parsed) {
      setSelectedCategory(parsed);
    }
  }, [categoryParam]);

  // Countdown timer for OTP resend cooldown
  useEffect(() => {
    if (otpCooldown <= 0) return;
    const timer = setInterval(() => {
      setOtpCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => clearInterval(timer);
  }, [otpCooldown]);

  // If already authenticated (and not mid-submit), redirect to authoritative destination
  useEffect(() => {
    if (!isAuthLoading && !loading && isAuthenticated) {
      if (
        isApprovedNgoUser ||
        isPendingActivation ||
        isSuspendedOrDeactivated ||
        isApplicant
      ) {
        const dest = determinePostLoginRedirect({
          organization:
            organization ??
            (isApprovedNgoUser
              ? ({ status: 'active' } as any)
              : isPendingActivation
                ? ({ status: 'pending' } as any)
                : isSuspendedOrDeactivated
                  ? ({ status: 'suspended' } as any)
                  : null),
          applications: applications ?? [],
          requestedRedirect: redirectParam,
          roles: dashboard?.user?.roles ?? [],
          preferredCategory: selectedCategory,
        });
        router.replace(dest);
      }
    }
  }, [
    isAuthLoading,
    loading,
    isAuthenticated,
    isApprovedNgoUser,
    isPendingActivation,
    isSuspendedOrDeactivated,
    isApplicant,
    organization,
    dashboard,
    applications,
    redirectParam,
    selectedCategory,
    router,
  ]);

  const handleSelectCategory = (category: NgoLoginCategory) => {
    if (category === selectedCategory) {
      setError(null);
      return;
    }
    setSelectedCategory(category);
    setError(null);
    setPassword('');
    setOtpCode('');
    setOtpStep('request');
    setOtpChallengeId(null);
    setOtpInfoMessage(null);
  };

  const handleCategoryKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    const count = NGO_ACCOUNT_CATEGORIES.length;
    let nextIndex: number | null = null;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
      nextIndex = (index + 1) % count;
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
      nextIndex = (index - 1 + count) % count;
    } else if (e.key === 'Home') {
      nextIndex = 0;
    } else if (e.key === 'End') {
      nextIndex = count - 1;
    }
    if (nextIndex !== null) {
      e.preventDefault();
      const targetCat = NGO_ACCOUNT_CATEGORIES[nextIndex].id;
      handleSelectCategory(targetCat);
      radioButtonRefs.current[targetCat]?.focus();
    }
  };

  const handleChangeAccountTypeFocus = () => {
    setError(null);
    setOtpStep('request');
    setOtpCode('');
    setOtpInfoMessage(null);
    radioButtonRefs.current[selectedCategory]?.focus();
    selectorContainerRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' });
  };

  const mapCommonApiError = (err: any): string | null => {
    const errCode = err?.code;
    const status = err?.status ?? err?.statusCode;

    if (
      err?.isUpstreamChallenge ||
      errCode === 'UPSTREAM_CHALLENGE' ||
      errCode === 'INVALID_RESPONSE' ||
      errCode === 'SERVICE_UNAVAILABLE' ||
      errCode === 'TIMEOUT' ||
      (typeof status === 'number' && status >= 500)
    ) {
      return SERVICE_UNAVAILABLE_MESSAGE;
    }
    if (
      errCode === 'NETWORK_ERROR' ||
      err?.name === 'TypeError' ||
      err?.message?.includes('fetch')
    ) {
      return NETWORK_FAILURE_MESSAGE;
    }
    return null;
  };

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail || !password) {
      setError(t.validation_error || 'Please enter both email and password.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.auth.login({ email: normalizedEmail, password });

      if (res.mfa_required) {
        setError(
          'Two-factor authentication (MFA) is required. Please use the administrative security portal.'
        );
        setPassword('');
        return;
      }

      // Fetch authoritative session, organization, dashboard roles, and applications from backend
      const refreshed = await refreshSession();
      if (refreshed && !refreshed.session) {
        setError(
          'Sign-in was accepted, but your authenticated session could not be established. Please ensure cookies are enabled and try again.'
        );
        return;
      }

      // Resolve authoritative post-login destination from backend roles & organization status
      const destination = determinePostLoginRedirect({
        organization: refreshed ? refreshed.organization : null,
        applications: refreshed ? refreshed.applications : [],
        requestedRedirect: redirectParam,
        roles: refreshed?.dashboard?.user?.roles ?? [],
        preferredCategory: selectedCategory,
      });

      router.replace(destination);
    } catch (err: any) {
      setPassword('');
      const common = mapCommonApiError(err);
      if (common) {
        setError(common);
        return;
      }
      const status = err?.status ?? err?.statusCode;
      if (status === 401) {
        setError(
          'Invalid email address or password. Please verify your credentials and try again.'
        );
      } else if (status === 403) {
        setError(
          'This account or organization has been suspended or restricted by Platform Administration.'
        );
      } else if (status === 429) {
        setError(
          getSafeUserErrorMessage(
            err,
            'Too many sign-in attempts. Please wait a moment and try again.'
          )
        );
      } else {
        setError(getSafeUserErrorMessage(err, t.error_state || 'Authentication failed.'));
      }
    } finally {
      setLoading(false);
    }
  };

  const requestMobileOtp = async (isResend = false) => {
    setError(null);
    const cleanedPhone = mobileNumber.trim().replace(/[\s\-()]/g, '');

    if (!cleanedPhone) {
      setError('Please enter your registered mobile number.');
      return;
    }
    if (!cleanedPhone.startsWith('+') || !/^\+\d{8,15}$/.test(cleanedPhone)) {
      setError(
        'Enter a valid international mobile number starting with "+" (for example, +919876543210).'
      );
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.auth.requestOtp({
        phone: cleanedPhone,
        purpose: 'login',
      });
      setMobileNumber(cleanedPhone);
      setOtpChallengeId(res.challenge_id);
      setOtpCode('');
      setOtpStep('verify');
      setOtpCooldown(res.resend_cooldown_seconds || 30);
      setOtpInfoMessage(
        isResend
          ? 'A new verification code has been requested if this mobile number is registered and eligible.'
          : res.message ||
              'If the mobile number is registered and eligible, an OTP has been sent.'
      );
    } catch (err: any) {
      const common = mapCommonApiError(err);
      if (common) {
        setError(common);
        return;
      }
      const status = err?.status ?? err?.statusCode;
      if (status === 429) {
        const waitSec = extractRetryAfterSeconds(err, 30);
        setOtpCooldown(waitSec);
        setError(
          getSafeUserErrorMessage(
            err,
            `Please wait ${waitSec} seconds before requesting another OTP.`
          )
        );
      } else if (status === 403) {
        setError(
          getSafeUserErrorMessage(
            err,
            'This account is currently restricted or suspended and cannot sign in.'
          )
        );
      } else if (status === 400 || status === 422) {
        setError(
          getSafeUserErrorMessage(
            err,
            'Please check your international mobile number format and try again.'
          )
        );
      } else {
        setError(
          getSafeUserErrorMessage(err, 'Unable to send OTP right now. Please try again.')
        );
      }
    } finally {
      setLoading(false);
    }
  };

  const handleRequestOtpSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await requestMobileOtp(false);
  };

  const handleVerifyOtpSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedOtp = otpCode.trim();
    if (!otpChallengeId) {
      setError('No active OTP request found. Please request a new OTP code.');
      setOtpStep('request');
      return;
    }
    if (!/^\d{4,10}$/.test(trimmedOtp)) {
      setError('Please enter the numeric OTP verification code sent to your mobile number.');
      return;
    }

    setLoading(true);
    try {
      const loginRes = await apiClient.auth.loginWithOtp({
        challenge_id: otpChallengeId,
        otp_code: trimmedOtp,
        client_type: 'web',
      });

      const refreshed = await refreshSession();
      if (refreshed && !refreshed.session) {
        setError(
          'OTP verification succeeded, but your authenticated session could not be established. Please ensure cookies are enabled and try again.'
        );
        return;
      }

      const authoritativeRoles =
        refreshed?.dashboard?.user?.roles && refreshed.dashboard.user.roles.length > 0
          ? refreshed.dashboard.user.roles
          : loginRes.roles ?? [];

      const destination = determinePostLoginRedirect({
        organization: refreshed ? refreshed.organization : null,
        applications: refreshed ? refreshed.applications : [],
        requestedRedirect: redirectParam,
        roles: authoritativeRoles,
        preferredCategory: selectedCategory,
      });

      router.replace(destination);
    } catch (err: any) {
      setOtpCode('');
      const common = mapCommonApiError(err);
      if (common) {
        setError(common);
        return;
      }
      const status = err?.status ?? err?.statusCode;
      if (status === 400) {
        setError(
          getSafeUserErrorMessage(
            err,
            'Invalid or expired OTP code. Please check the code or request a new one.'
          )
        );
      } else if (status === 403) {
        setError(
          getSafeUserErrorMessage(
            err,
            'Your NGO membership is not currently active or approved for sign-in.'
          )
        );
      } else if (status === 409) {
        setError(
          'This OTP code has already been used or superseded. Please request a new code.'
        );
      } else if (status === 423) {
        setError(
          'Too many incorrect OTP attempts. This verification code is locked — please request a new OTP.'
        );
      } else if (status === 429) {
        setError(
          getSafeUserErrorMessage(
            err,
            'Too many verification attempts. Please wait a moment and try again.'
          )
        );
      } else {
        setError(getSafeUserErrorMessage(err, 'OTP verification failed. Please try again.'));
      }
    } finally {
      setLoading(false);
    }
  };

  const ActiveIcon = activeCategory.icon;

  return (
    <div className="w-full max-w-xl bg-white rounded-2xl shadow-xl border border-slate-200 overflow-hidden font-sans">
      {/* Brand Header */}
      <div className="bg-slate-900 px-6 sm:px-8 py-6 text-white text-center">
        <Link href="/" className="inline-flex items-center gap-2 group mb-3">
          <div className="w-10 h-10 rounded-xl bg-teal-600 flex items-center justify-center text-white shadow-md shadow-teal-900/40 group-hover:bg-teal-500 transition-colors">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <span className="font-extrabold text-lg tracking-tight text-white">UniteCare</span>
        </Link>
        <h1 className="text-xl font-bold tracking-tight text-white">
          NGO Portal Sign In
        </h1>
        <p className="text-xs text-slate-300 mt-1 max-w-md mx-auto">
          Select your NGO account category below to sign in with your approved authentication method.
        </p>
      </div>

      {/* Login Card Body */}
      <div className="p-6 sm:p-8 space-y-6">
        {/* Step 1: Account Category Selector */}
        <section ref={selectorContainerRef} aria-labelledby="account-category-heading">
          <div className="flex items-center justify-between mb-2.5">
            <h2
              id="account-category-heading"
              className="text-xs font-bold text-slate-700 uppercase tracking-wider"
            >
              1. Select Account Type
            </h2>
            <span className="text-[11px] font-medium text-slate-500">
              NGO Members Only
            </span>
          </div>

          <div
            role="radiogroup"
            aria-label="Select NGO account category"
            data-testid="ngo-account-type-selector"
            className="grid grid-cols-1 sm:grid-cols-2 gap-2.5"
          >
            {NGO_ACCOUNT_CATEGORIES.map((category, index) => {
              const Icon = category.icon;
              const isSelected = category.id === selectedCategory;
              const isLastOdd =
                index === NGO_ACCOUNT_CATEGORIES.length - 1 &&
                NGO_ACCOUNT_CATEGORIES.length % 2 === 1;

              return (
                <button
                  key={category.id}
                  ref={(el) => {
                    radioButtonRefs.current[category.id] = el;
                  }}
                  type="button"
                  role="radio"
                  aria-checked={isSelected}
                  tabIndex={isSelected ? 0 : -1}
                  disabled={loading}
                  data-testid={`login-category-${category.id}`}
                  onClick={() => handleSelectCategory(category.id)}
                  onKeyDown={(e) => handleCategoryKeyDown(e, index)}
                  className={`text-left p-3 rounded-xl border transition-all focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-1 ${
                    isLastOdd ? 'sm:col-span-2' : ''
                  } ${
                    isSelected
                      ? 'border-teal-600 bg-teal-50/70 shadow-sm ring-1 ring-teal-600/20'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50'
                  } disabled:opacity-60`}
                >
                  <div className="flex items-start gap-2.5">
                    <div
                      className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${
                        isSelected
                          ? 'bg-teal-600 text-white'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span
                          className={`text-xs font-bold ${
                            isSelected ? 'text-teal-950' : 'text-slate-900'
                          }`}
                        >
                          {category.title}
                        </span>
                        <span
                          className={`text-[10px] font-semibold px-2 py-0.5 rounded-full whitespace-nowrap ${
                            category.authMethod === 'mobile_otp'
                              ? isSelected
                                ? 'bg-indigo-100 text-indigo-800 border border-indigo-200'
                                : 'bg-slate-100 text-slate-600'
                              : isSelected
                                ? 'bg-teal-100 text-teal-800 border border-teal-200'
                                : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {category.authBadge}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5 leading-snug">
                        {category.shortSubtitle}
                      </p>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Active Category Header + Change Account Type Control */}
        <div className="pt-4 border-t border-slate-200">
          <div className="flex items-start justify-between gap-3 mb-4">
            <div className="flex items-start gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-lg bg-slate-900 text-teal-400 flex items-center justify-center shrink-0">
                <ActiveIcon className="w-4 h-4" />
              </div>
              <div className="min-w-0">
                <h2
                  data-testid="active-login-category-title"
                  className="text-sm font-bold text-slate-900"
                >
                  2. {activeCategory.title} Sign In
                </h2>
                <p
                  data-testid="active-login-instructions"
                  className="text-xs text-slate-600 mt-0.5 leading-relaxed"
                >
                  {activeCategory.instructions}
                </p>
              </div>
            </div>

            <button
              type="button"
              data-testid="change-account-type-btn"
              disabled={loading}
              onClick={handleChangeAccountTypeFocus}
              className="shrink-0 inline-flex items-center gap-1 text-[11px] font-semibold text-teal-700 hover:text-teal-800 hover:underline focus:outline-none focus:ring-2 focus:ring-teal-500 rounded px-1.5 py-1"
            >
              <ArrowLeft className="w-3 h-3" />
              <span>Change account type</span>
            </button>
          </div>

          {/* Error Alert */}
          {error && (
            <div
              role="alert"
              className="mb-4 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2.5 shadow-sm"
            >
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div className="flex-1 font-medium">{error}</div>
            </div>
          )}

          {/* Success / Info Status Banner (OTP Flow) */}
          {otpInfoMessage && activeCategory.authMethod === 'mobile_otp' && (
            <div
              role="status"
              aria-live="polite"
              data-testid="otp-status-banner"
              className="mb-4 p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 flex items-start gap-2.5 shadow-sm"
            >
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              <div className="flex-1 font-medium">{otpInfoMessage}</div>
            </div>
          )}

          {/* Dynamic Credential Form: Email + Password */}
          {activeCategory.authMethod === 'email_password' && (
            <form
              onSubmit={handlePasswordSubmit}
              data-testid="email-password-login-form"
              className="space-y-4"
              noValidate
            >
              {/* Email Input */}
              <div>
                <label
                  htmlFor="login-email"
                  className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5"
                >
                  {t.email || 'Email Address'} <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder={activeCategory.emailPlaceholder || 'member@example-ngo.org'}
                    disabled={loading}
                    aria-invalid={Boolean(error)}
                    className="w-full pl-9 pr-3.5 py-2.5 text-xs border border-slate-300 rounded-lg text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 disabled:bg-slate-100 disabled:text-slate-500 transition-all"
                  />
                </div>
              </div>

              {/* Password Input with Show/Hide Toggle */}
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label
                    htmlFor="login-password"
                    className="block text-xs font-semibold text-slate-700 uppercase tracking-wider"
                  >
                    {t.password || 'Password'} <span className="text-rose-500">*</span>
                  </label>
                  <Link
                    href="/forgot-password"
                    className="text-[11px] font-semibold text-teal-700 hover:text-teal-800 hover:underline"
                  >
                    {t.forgot_password || 'Forgot password?'}
                  </Link>
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="login-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    disabled={loading}
                    aria-invalid={Boolean(error)}
                    className="w-full pl-9 pr-10 py-2.5 text-xs border border-slate-300 rounded-lg text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 disabled:bg-slate-100 disabled:text-slate-500 transition-all"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 focus:outline-none p-1"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? (
                      <EyeOff className="w-4 h-4" />
                    ) : (
                      <Eye className="w-4 h-4" />
                    )}
                  </button>
                </div>
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs rounded-lg shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-60 flex items-center justify-center gap-2 transition-all mt-2"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>{t.login_signing_in || 'Signing In...'}</span>
                  </>
                ) : (
                  <>
                    <span>{t.sign_in || 'Sign In'}</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          )}

          {/* Dynamic Credential Form: Registered Mobile Number + OTP (Step 1: Request OTP) */}
          {activeCategory.authMethod === 'mobile_otp' && otpStep === 'request' && (
            <form
              onSubmit={handleRequestOtpSubmit}
              data-testid="mobile-otp-request-form"
              className="space-y-4"
              noValidate
            >
              <div>
                <label
                  htmlFor="login-mobile"
                  className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5"
                >
                  Registered Mobile Number <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="login-mobile"
                    type="tel"
                    required
                    autoComplete="tel"
                    value={mobileNumber}
                    onChange={(e) => setMobileNumber(e.target.value)}
                    placeholder="+919876543210"
                    disabled={loading}
                    aria-invalid={Boolean(error)}
                    aria-describedby="login-mobile-help"
                    className="w-full pl-9 pr-3.5 py-2.5 text-xs border border-slate-300 rounded-lg text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 disabled:bg-slate-100 disabled:text-slate-500 transition-all"
                  />
                </div>
                <p id="login-mobile-help" className="text-[11px] text-slate-500 mt-1.5">
                  Include your country code starting with &ldquo;+&rdquo; (for example,{' '}
                  <span className="font-mono text-slate-700">+919876543210</span>).
                </p>
              </div>

              <button
                type="submit"
                data-testid="request-otp-btn"
                disabled={loading || otpCooldown > 0}
                className="w-full py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs rounded-lg shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-60 flex items-center justify-center gap-2 transition-all"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Requesting OTP...</span>
                  </>
                ) : otpCooldown > 0 ? (
                  <span>Please wait {otpCooldown}s before requesting OTP</span>
                ) : (
                  <>
                    <span>Request OTP</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
          )}

          {/* Dynamic Credential Form: Registered Mobile Number + OTP (Step 2: Verify OTP) */}
          {activeCategory.authMethod === 'mobile_otp' && otpStep === 'verify' && (
            <form
              onSubmit={handleVerifyOtpSubmit}
              data-testid="mobile-otp-verify-form"
              className="space-y-4"
              noValidate
            >
              <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                <span className="text-slate-600">
                  Mobile:{' '}
                  <strong className="font-mono text-slate-900">
                    {maskPhoneForDisplay(mobileNumber)}
                  </strong>
                </span>
                <button
                  type="button"
                  data-testid="change-mobile-number-btn"
                  disabled={loading}
                  onClick={() => {
                    setOtpStep('request');
                    setOtpCode('');
                    setError(null);
                    setOtpInfoMessage(null);
                  }}
                  className="text-[11px] font-semibold text-teal-700 hover:text-teal-800 hover:underline"
                >
                  Change mobile number
                </button>
              </div>

              <div>
                <label
                  htmlFor="login-otp"
                  className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5"
                >
                  One-Time Verification Code (OTP) <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="login-otp"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={10}
                    required
                    value={otpCode}
                    onChange={(e) => setOtpCode(e.target.value.replace(/[^\d]/g, ''))}
                    placeholder="Enter 6-digit OTP"
                    disabled={loading}
                    aria-invalid={Boolean(error)}
                    className="w-full pl-9 pr-3.5 py-2.5 text-sm font-mono tracking-[0.2em] border border-slate-300 rounded-lg text-slate-900 placeholder-slate-400 placeholder:tracking-normal placeholder:font-sans focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 disabled:bg-slate-100 disabled:text-slate-500 transition-all"
                  />
                </div>
              </div>

              <button
                type="submit"
                data-testid="verify-otp-btn"
                disabled={loading}
                className="w-full py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs rounded-lg shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-60 flex items-center justify-center gap-2 transition-all"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Verifying OTP...</span>
                  </>
                ) : (
                  <>
                    <span>Verify &amp; Sign In</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>

              <div className="flex items-center justify-between pt-1">
                <span className="text-[11px] text-slate-500">
                  Didn&apos;t receive the verification code?
                </span>
                <button
                  type="button"
                  data-testid="resend-otp-btn"
                  disabled={loading || otpCooldown > 0}
                  onClick={() => requestMobileOtp(true)}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800 hover:underline disabled:text-slate-400 disabled:no-underline disabled:cursor-not-allowed"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>
                    {otpCooldown > 0 ? `Resend OTP in ${otpCooldown}s` : 'Resend OTP'}
                  </span>
                </button>
              </div>
            </form>
          )}
        </div>

        {/* Role Authority & Onboarding Notice */}
        <div className="pt-5 border-t border-slate-200 space-y-4 text-center">
          <p className="text-[11px] text-slate-500 leading-relaxed">
            Workspace access, NGO membership, and branch permissions are always resolved directly from your approved UniteCare identity records after authentication.
          </p>

          <div>
            <p className="text-xs text-slate-500">
              {locale === 'en'
                ? 'Joining an existing verified NGO or registering a new organization?'
                : t.login_no_account ||
                  'Joining an existing verified NGO or registering a new organization?'}
            </p>
            <Link
              href="/register"
              className="inline-flex items-center gap-1.5 mt-1.5 font-semibold text-xs text-teal-700 hover:text-teal-800 hover:underline"
            >
              <span>
                {locale === 'en'
                  ? 'Start NGO Registration or Membership Application'
                  : t.login_register_cta || 'Start NGO Registration Application'}
              </span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
          <div className="text-xs text-slate-500 font-semibold">Loading sign in...</div>
        </div>
      }
    >
      <LoginFormContent />
    </Suspense>
  );
}
