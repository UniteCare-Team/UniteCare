'use client';

import React, { useState, useEffect, Suspense } from 'react';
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
import { determinePostLoginRedirect } from '@/lib/route-policy';
import {
  ShieldCheck,
  Lock,
  Mail,
  Eye,
  EyeOff,
  AlertCircle,
  Loader2,
  ArrowRight,
} from 'lucide-react';

function LoginFormContent() {
  const { locale, t } = useLanguage();
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectParam = searchParams.get('redirect');

  const {
    refreshSession,
    organization,
    applications,
    isAuthenticated,
    isApprovedNgoUser,
    isPendingActivation,
    isApplicant,
    isSuspendedOrDeactivated,
    isLoading: isAuthLoading,
  } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
    applications,
    redirectParam,
    router,
  ]);

  const handleSubmit = async (e: React.FormEvent) => {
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
        setError('Two-factor authentication (MFA) is required. Please use the administrative security portal.');
        setPassword('');
        return;
      }

      // 2. Fetch authoritative session and profile from backend
      const refreshed = await refreshSession();
      if (refreshed && !refreshed.session) {
        setError(
          'Sign-in was accepted, but your authenticated session could not be established. Please ensure cookies are enabled and try again.'
        );
        return;
      }

      // 3. Resolve authoritative post-login destination
      const destination = determinePostLoginRedirect({
        organization: refreshed ? refreshed.organization : null,
        applications: refreshed ? refreshed.applications : [],
        requestedRedirect: redirectParam,
      });

      router.replace(destination);
    } catch (err: any) {
      setPassword('');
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
        setError(SERVICE_UNAVAILABLE_MESSAGE);
      } else if (
        errCode === 'NETWORK_ERROR' ||
        err?.name === 'TypeError' ||
        err?.message?.includes('fetch')
      ) {
        setError(NETWORK_FAILURE_MESSAGE);
      } else if (status === 401) {
        setError('Invalid email address or password. Please verify your credentials and try again.');
      } else if (status === 403) {
        setError('This account or organization has been suspended or restricted by Platform Administration.');
      } else if (status === 429) {
        setError(getSafeUserErrorMessage(err, 'Too many sign-in attempts. Please wait a moment and try again.'));
      } else {
        setError(getSafeUserErrorMessage(err, t.error_state || 'Authentication failed.'));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-md bg-white rounded-2xl shadow-xl border border-slate-200 overflow-hidden font-sans">
      {/* Brand Header */}
      <div className="bg-slate-900 px-8 py-6 text-white text-center">
        <Link href="/" className="inline-flex items-center gap-2 group mb-3">
          <div className="w-10 h-10 rounded-xl bg-teal-600 flex items-center justify-center text-white shadow-md shadow-teal-900/40 group-hover:bg-teal-500 transition-colors">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <span className="font-extrabold text-lg tracking-tight text-white">UniteCare</span>
        </Link>
        <h1 className="text-xl font-bold tracking-tight text-white">
          {t.ngo_login || 'NGO Administrator Login'}
        </h1>
        <p className="text-xs text-slate-400 mt-1 max-w-xs mx-auto">
          {t.login_title || 'Sign in with your registered NGO administrator or applicant account.'}
        </p>
      </div>

      {/* Login Card Body */}
      <div className="p-8">
        {error && (
          <div
            role="alert"
            className="mb-5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2.5 shadow-sm"
          >
            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
            <div className="flex-1 font-medium">{error}</div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {/* Email Input */}
          <div>
            <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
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
                placeholder="admin@example-ngo.org"
                disabled={loading}
                aria-invalid={Boolean(error)}
                className="w-full pl-9 pr-3.5 py-2.5 text-xs border border-slate-300 rounded-lg text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500 disabled:bg-slate-100 disabled:text-slate-500 transition-all"
              />
            </div>
          </div>

          {/* Password Input with Show/Hide Toggle */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label htmlFor="login-password" className="block text-xs font-semibold text-slate-700 uppercase tracking-wider">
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
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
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

        {/* New Organization CTA */}
        <div className="mt-6 pt-5 border-t border-slate-200 text-center">
          <p className="text-xs text-slate-500">
            {locale === 'en'
              ? 'Applying as a new humanitarian organization?'
              : t.login_no_account || 'Applying as a new humanitarian organization?'}
          </p>
          <Link
            href="/register"
            className="inline-flex items-center gap-1.5 mt-2 font-semibold text-xs text-teal-700 hover:text-teal-800 hover:underline"
          >
            <span>
              {locale === 'en'
                ? 'Start NGO Registration Application'
                : t.login_register_cta || 'Start NGO Registration Application'}
            </span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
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
