'use client';

import React, { useEffect } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  ShieldCheck,
  FileText,
  UserPlus,
  Globe,
  LogOut,
  LogIn,
  Loader2,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { useAuth } from '@/lib/auth-context';
import { Locale } from '@unitecare/api-client';

export default function ApplicantLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const rawPathname = usePathname();
  const pathname = rawPathname || '/applications';
  const { language, setLanguage, t } = useLanguage();
  const { session, dashboard, isLoading, isAuthenticated, logout } = useAuth();

  // Application tracking requires authentication; /register is open to all
  const isProtectedApplicantRoute = pathname === '/applications' || pathname.startsWith('/applications/');

  useEffect(() => {
    if (!isLoading && isProtectedApplicantRoute && !isAuthenticated) {
      const redirectParam = encodeURIComponent(pathname);
      router.replace(`/login?redirect=${redirectParam}`);
    }
  }, [isLoading, isProtectedApplicantRoute, isAuthenticated, pathname, router]);

  // Loading state when accessing protected applicant routes
  if (isLoading && isProtectedApplicantRoute) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-6 text-center font-sans"
      >
        <Loader2 className="w-10 h-10 text-teal-600 animate-spin mb-4" />
        <span className="sr-only">Loading</span>
        <h2 className="text-base font-semibold text-slate-800">Verifying Applicant Access</h2>
        <p className="text-xs text-slate-500 mt-1 max-w-sm">
          Checking applicant credentials and onboarding status...
        </p>
      </div>
    );
  }

  // Redirecting state when unauthenticated
  if (!isLoading && isProtectedApplicantRoute && !isAuthenticated) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-6 text-center font-sans"
      >
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin mb-3" />
        <p className="text-sm font-semibold text-slate-700">Redirecting to sign-in...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 font-sans">
      {/* Dedicated Applicant Primary Header */}
      <header className="bg-slate-900 border-b border-slate-800 text-white sticky top-0 z-40 shadow-sm">
        <div className="max-w-7xl mx-auto px-3 sm:px-6 min-h-16 py-2 flex items-center justify-between gap-2 sm:gap-3">
          {/* Brand & Portal Type */}
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <Link href="/" className="flex items-center gap-2 sm:gap-2.5 group shrink-0">
              <div className="w-8 h-8 rounded-lg bg-teal-600 flex items-center justify-center text-white shadow-md shadow-teal-900/30 group-hover:bg-teal-500 transition-colors">
                <ShieldCheck className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="font-bold text-sm sm:text-base tracking-tight text-white">UniteCare</span>
                  <span className="w-1.5 h-1.5 rounded-full bg-teal-400"></span>
                </div>
                <span className="hidden sm:block text-[10px] text-slate-400 font-medium -mt-0.5">
                  NGO Onboarding &amp; Verification
                </span>
              </div>
            </Link>

            <span
              data-testid="primary-header-onboarding-label"
              className="inline-flex items-center text-[10px] sm:text-[11px] font-semibold uppercase tracking-wider text-teal-300 bg-teal-950/70 border border-teal-800/60 px-2 sm:px-2.5 py-0.5 rounded-full whitespace-nowrap shrink-0"
            >
              NGO Onboarding
            </span>

            {/* Quick Navigation for Applicants */}
            <nav className="hidden md:flex items-center ml-2 pl-4 border-l border-slate-800 gap-1">
              <Link
                href="/applications"
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
                  pathname.startsWith('/applications')
                    ? 'bg-teal-950/80 text-teal-300 border border-teal-800/60'
                    : 'text-slate-300 hover:text-white hover:bg-slate-800'
                }`}
              >
                <FileText className="w-3.5 h-3.5" />
                <span>{t.nav_my_applications || 'My Applications'}</span>
              </Link>
              <Link
                href="/register"
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
                  pathname === '/register'
                    ? 'bg-teal-950/80 text-teal-300 border border-teal-800/60'
                    : 'text-slate-300 hover:text-white hover:bg-slate-800'
                }`}
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>{language === 'en' ? 'New Registration' : t.nav_register_ngo || 'New Registration'}</span>
              </Link>
            </nav>
          </div>

          {/* Right Controls */}
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            {/* Language Switcher */}
            <div className="flex items-center bg-slate-800 border border-slate-700/80 rounded-lg p-0.5 text-[11px] sm:text-xs">
              <div className="px-1.5 text-slate-400 hidden sm:block">
                <Globe className="w-3.5 h-3.5" />
              </div>
              {(['en', 'hi', 'bn'] as Locale[]).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  onClick={() => setLanguage(lang)}
                  className={`px-1.5 sm:px-2 py-1 rounded font-medium uppercase transition-all ${
                    language === lang
                      ? 'bg-teal-600 text-white shadow-sm'
                      : 'text-slate-300 hover:text-white'
                  }`}
                >
                  {lang}
                </button>
              ))}
            </div>

            {/* Session Info or Login CTA */}
            {session ? (
              <div className="flex items-center gap-2 pl-2 border-l border-slate-800">
                <div className="hidden lg:flex flex-col text-right">
                  <span className="text-xs font-medium text-slate-200">
                    {dashboard?.user?.full_name ||
                      (session.user_id ? `Applicant (${session.user_id.slice(0, 8)})` : 'Applicant Account')}
                  </span>
                  <span className="text-[10px] text-teal-400">
                    {dashboard?.organization?.display_name ||
                      dashboard?.organization?.name ||
                      dashboard?.user?.email ||
                      'NGO Onboarding Account'}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => logout()}
                  className="inline-flex items-center gap-1 px-2 sm:px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-rose-950/60 hover:text-rose-300 hover:border-rose-800/60 border border-slate-700 text-xs font-medium text-slate-300 transition-colors whitespace-nowrap"
                  title="Sign out of applicant account"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Sign Out</span>
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm transition-colors whitespace-nowrap"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Sign In</span>
              </Link>
            )}
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 lg:p-8">
        {children}
      </main>

      {/* Applicant Footer */}
      <footer className="border-t border-slate-200 bg-white py-6 px-4">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-500">
          <p>
            UniteCare Statutory Non-Profit Verification Portal • Indian Societies Registration, Trusts Act, & Section 8 Compliance
          </p>
          <div className="flex items-center gap-4">
            <Link href="/" className="hover:text-slate-800 transition-colors">
              Public Welcome
            </Link>
            <Link href="/register" className="hover:text-slate-800 transition-colors">
              Application Guide
            </Link>
            <a href="mailto:support@unitecare.org" className="hover:text-slate-800 transition-colors">
              support@unitecare.org
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
