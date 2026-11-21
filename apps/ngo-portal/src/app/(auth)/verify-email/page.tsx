'use client';

import React, { useState, useEffect, Suspense } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ArrowRight,
  Mail,
  KeyRound,
  Globe,
  Shield,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import { getSafeUserErrorMessage } from '@unitecare/api-client';

function VerifyEmailContent() {
  const { t, language, setLanguage } = useLanguage();
  const searchParams = useSearchParams();

  const [token, setToken] = useState('');
  const [loading, setLoading] = useState(false);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const verifyToken = async (tok: string) => {
    if (!tok.trim()) return;
    setLoading(true);
    setError(null);
    try {
      await apiClient.verifyApplicantEmail({ token: tok.trim() });
      setVerified(true);
    } catch (err: any) {
      setError(
        getSafeUserErrorMessage(err, 'Verification token is invalid, expired, or already used.')
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const tokenParam = searchParams.get('token');
    if (tokenParam) {
      setToken(tokenParam);
      verifyToken(tokenParam);
    }
  }, [searchParams]);

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (token.trim()) verifyToken(token);
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans">
      {/* Top Navbar */}
      <header className="bg-slate-900 border-b border-slate-800 text-white sticky top-0 z-40 shadow-sm">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center text-white shadow-md">
              <Shield className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-1.5">
                <span className="font-bold text-base tracking-tight text-white">UniteCare</span>
                <span className="w-1.5 h-1.5 rounded-full bg-amber-400"></span>
              </div>
              <span className="text-[11px] text-slate-400 font-medium block -mt-0.5">
                Humanitarian Platform
              </span>
            </div>
          </Link>

          {/* Language Switcher */}
          <div className="flex items-center bg-slate-800 border border-slate-700/80 rounded-lg p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setLanguage('en')}
              className={`px-2 py-1 rounded font-medium transition-all ${
                language === 'en' ? 'bg-teal-600 text-white shadow-sm' : 'text-slate-300 hover:text-white'
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => setLanguage('hi')}
              className={`px-2 py-1 rounded font-medium transition-all ${
                language === 'hi' ? 'bg-teal-600 text-white shadow-sm' : 'text-slate-300 hover:text-white'
              }`}
            >
              HI
            </button>
            <button
              type="button"
              onClick={() => setLanguage('bn')}
              className={`px-2 py-1 rounded font-medium transition-all ${
                language === 'bn' ? 'bg-teal-600 text-white shadow-sm' : 'text-slate-300 hover:text-white'
              }`}
            >
              BN
            </button>
          </div>
        </div>
      </header>

      {/* Main Verification Card */}
      <main className="flex-1 flex items-center justify-center p-4 sm:p-6">
        <div className="w-full max-w-md bg-white rounded-2xl shadow-xl border border-slate-200 overflow-hidden animate-fade-in">
          {/* Card Banner */}
          <div className="bg-slate-900 px-6 py-6 text-white text-center">
            <div className="w-12 h-12 mx-auto rounded-2xl bg-teal-600/30 border border-teal-500/40 flex items-center justify-center text-teal-400 mb-3 shadow-lg">
              <ShieldCheck className="w-6 h-6" />
            </div>
            <h1 className="text-xl font-bold tracking-tight text-white">
              {(t as any).applicant_email_verification || 'Applicant Email Verification'}
            </h1>
            <p className="text-xs text-slate-400 mt-1 max-w-xs mx-auto">
              {(t as any).verify_email_subtitle || 'Confirm your email address to activate your authorized onboarding account.'}
            </p>
          </div>

          <div className="p-6">
            {/* Loading state */}
            {loading && (
              <div className="py-8 text-center space-y-3">
                <Loader2 className="w-8 h-8 mx-auto animate-spin text-teal-600" />
                <p className="text-xs font-semibold text-slate-700">
                  {(t as any).loading || 'Verifying statutory security token with UniteCare identity service...'}
                </p>
              </div>
            )}

            {/* Error state */}
            {error && !loading && (
              <div className="mb-4 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2.5">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold text-rose-900">Verification Failed</div>
                  <div className="mt-0.5 text-rose-700">{error}</div>
                </div>
              </div>
            )}

            {/* Verified Success state */}
            {verified && (
              <div className="py-4 text-center space-y-4">
                <div className="w-14 h-14 mx-auto rounded-full bg-emerald-100 border border-emerald-300 flex items-center justify-center text-emerald-600 shadow-sm">
                  <CheckCircle2 className="w-8 h-8" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    {(t as any).verification_complete_title || 'Email Successfully Verified!'}
                  </h2>
                  <p className="text-xs text-slate-500 mt-1">
                    {(t as any).verification_complete_desc || 'Your applicant credentials have been activated. You can now proceed to your NGO onboarding application.'}
                  </p>
                </div>

                <div className="pt-2 flex flex-col gap-2">
                  <Link
                    href="/register"
                    className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs rounded-lg shadow-sm transition-colors"
                  >
                    <span>{(t as any).continue_registration || 'Continue NGO Registration'}</span>
                    <ArrowRight className="w-4 h-4" />
                  </Link>

                  <Link
                    href="/login"
                    className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs rounded-lg transition-colors"
                  >
                    <span>{(t as any).sign_in || 'Sign In to NGO Portal'}</span>
                  </Link>
                </div>
              </div>
            )}

            {/* Manual Token Form */}
            {!verified && !loading && (
              <form onSubmit={handleManualSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {(t as any).verification_token_label || 'Verification Token'} <span className="text-rose-500">*</span>
                  </label>
                  <div className="relative">
                    <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
                    <input
                      type="text"
                      value={token}
                      onChange={(e) => setToken(e.target.value)}
                      placeholder={(t as any).verification_token_placeholder || 'Paste your 32-character verification token'}
                      required
                      className="w-full pl-9 pr-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                    />
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    The token provided in your applicant registration confirmation or administrator dispatch.
                  </p>
                </div>

                <button
                  type="submit"
                  disabled={loading || !token.trim()}
                  className="w-full py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs rounded-lg shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-50 flex items-center justify-center gap-2 transition-colors"
                >
                  <ShieldCheck className="w-4 h-4" />
                  <span>{(t as any).verify_email_button || 'Verify Email Address'}</span>
                </button>

                <div className="pt-3 border-t border-slate-200 text-center">
                  <span className="text-[11px] text-slate-500">Need a new applicant account? </span>
                  <Link href="/register" className="text-[11px] font-semibold text-teal-700 hover:underline">
                    {(t as any).return_to_onboarding || 'Return to Onboarding'}
                  </Link>
                </div>
              </form>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
          <div className="text-xs text-slate-500 font-semibold">Loading verification page...</div>
        </div>
      }
    >
      <VerifyEmailContent />
    </Suspense>
  );
}
