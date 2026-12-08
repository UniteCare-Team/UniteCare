'use client';

import React from 'react';
import Link from 'next/link';
import {
  Globe,
  LogIn,
  ArrowRight,
  Mail,
  Shield,
  Smartphone,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { Locale } from '@unitecare/api-client';
import {
  BrandIconBadge,
  BrandLockup,
  UNITECARE_SLOGAN,
} from '@/components/BrandLogo';

export default function PublicLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { language, setLanguage, t } = useLanguage();

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 font-sans selection:bg-teal-500 selection:text-white">
      {/* Public Sticky Navigation Bar */}
      <header className="bg-slate-900/95 backdrop-blur-md border-b border-slate-800 text-white sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-20 flex items-center justify-between">
          {/* Brand Identity */}
          <Link href="/" className="flex items-center gap-2.5 group shrink-0">
            <span className="hidden md:inline-flex">
              <BrandLockup onDark size="sm" />
            </span>
            <span className="inline-flex md:hidden items-center gap-2">
              <BrandIconBadge size="md" />
              <span className="font-extrabold text-lg tracking-tight text-white">UniteCare</span>
            </span>
          </Link>

          {/* Center Navigation Links */}
          <nav className="hidden lg:flex items-center gap-8 text-sm font-medium text-slate-300">
            <a href="#mission" className="hover:text-teal-400 transition-colors">
              Mission
            </a>
            <a href="#how-it-works" className="hover:text-teal-400 transition-colors">
              How It Works
            </a>
            <a href="#benefits" className="hover:text-teal-400 transition-colors">
              NGO Network
            </a>
            <a href="#impact" className="hover:text-teal-400 transition-colors">
              Community Impact
            </a>
            <a href="#trust" className="hover:text-teal-400 transition-colors">
              Trust & Compliance
            </a>
            <a href="#faq" className="hover:text-teal-400 transition-colors">
              FAQ
            </a>
            <Link href="/download" className="text-teal-300 hover:text-teal-200 font-semibold transition-colors">
              Android App
            </Link>
          </nav>

          {/* Right Action Buttons */}
          <div className="flex items-center gap-3 sm:gap-4">
            {/* Language Switcher */}
            <div className="flex items-center bg-slate-800/90 border border-slate-700/80 rounded-lg p-0.5 text-xs">
              <div className="px-1.5 text-slate-400 hidden xs:block">
                <Globe className="w-3.5 h-3.5" />
              </div>
              {(['en', 'hi', 'bn'] as Locale[]).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  onClick={() => setLanguage(lang)}
                  className={`px-2 py-1 rounded font-medium uppercase transition-all ${
                    language === lang
                      ? 'bg-teal-600 text-white shadow-sm'
                      : 'text-slate-300 hover:text-white'
                  }`}
                >
                  {lang}
                </button>
              ))}
            </div>

            {/* Mobile/Tablet Android Download Link (always reachable without desktop nav) */}
            <Link
              href="/download"
              className="lg:hidden inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-teal-700/70 bg-teal-950/60 text-teal-200 hover:text-white text-xs font-semibold transition-colors"
              aria-label="Download Android App"
            >
              <Smartphone className="w-3.5 h-3.5" />
              <span className="hidden xs:inline">App</span>
            </Link>

            {/* Secondary CTA: Apply as Volunteer */}
            <Link
              href="/volunteer/apply"
              className="hidden md:inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600/90 hover:bg-emerald-500 text-white text-xs font-semibold shadow-sm transition-colors"
            >
              <span>Apply as Volunteer</span>
            </Link>

            {/* Secondary CTA: Sign In */}
            <Link
              href="/login"
              className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-slate-200 hover:text-white hover:bg-slate-800 border border-slate-700 text-xs font-semibold transition-colors"
            >
              <LogIn className="w-3.5 h-3.5" />
              <span>{t.sign_in || 'Sign In'}</span>
            </Link>

            {/* Primary CTA: Apply as a New NGO */}
            <Link
              href="/register"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs sm:text-sm font-semibold shadow-md shadow-teal-900/30 transition-all duration-150"
            >
              <span>{language === 'en' ? 'Apply as NGO' : t.nav_register_ngo || 'Apply as NGO'}</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </header>

      {/* Page Body */}
      <main className="flex-1">{children}</main>

      {/* Comprehensive Public Footer */}
      <footer className="bg-slate-900 border-t border-slate-800 text-slate-400 pt-16 pb-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-10 pb-12 border-b border-slate-800">
            {/* Brand Summary */}
            <div className="lg:col-span-2 space-y-4">
              <Link href="/" className="inline-block">
                <BrandLockup onDark size="md" />
              </Link>
              <p className="text-xs font-semibold uppercase tracking-wider text-teal-300">
                {UNITECARE_SLOGAN}
              </p>
              <p className="text-sm text-slate-400 leading-relaxed max-w-sm">
                UniteCare connects verified humanitarian organizations, emergency responders, and grassroots communities into an authoritative, rapid-response disaster coordination platform across India.
              </p>
              <div className="flex flex-wrap items-center gap-2.5 pt-2">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-800 border border-slate-700 text-xs text-slate-300">
                  <Shield className="w-3 h-3 text-teal-400" />
                  <span>Statutory Non-Profit Verification</span>
                </span>
                <span className="inline-flex items-center px-3 py-1 rounded-full bg-slate-800 border border-slate-700 text-xs text-slate-300">
                  Humanitarian Disaster Grid
                </span>
              </div>
            </div>

            {/* Column 1: Platform */}
            <div className="space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Platform Architecture
              </h4>
              <ul className="space-y-2 text-sm">
                <li>
                  <a href="#how-it-works" className="hover:text-white transition-colors">
                    How It Works
                  </a>
                </li>
                <li>
                  <a href="#mission" className="hover:text-white transition-colors">
                    Disaster Relief Grid
                  </a>
                </li>
                <li>
                  <a href="#trust" className="hover:text-white transition-colors">
                    Multi-Tenant Isolation
                  </a>
                </li>
                <li>
                  <a href="#benefits" className="hover:text-white transition-colors">
                    Decoupled Governance
                  </a>
                </li>
              </ul>
            </div>

            {/* Column 2: NGOs & Non-Profits */}
            <div className="space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                NGO Portal
              </h4>
              <ul className="space-y-2 text-sm">
                <li>
                  <Link href="/register" className="hover:text-white transition-colors text-teal-400 font-medium">
                    Apply as a New NGO
                  </Link>
                </li>
                <li>
                  <Link href="/volunteer/apply" className="hover:text-white transition-colors text-emerald-400 font-medium">
                    Apply as a Volunteer
                  </Link>
                </li>
                <li>
                  <Link href="/volunteer/status" className="hover:text-white transition-colors">
                    Track Volunteer Application
                  </Link>
                </li>
                <li>
                  <Link href="/volunteer/invite" className="hover:text-white transition-colors">
                    Accept Volunteer Invitation
                  </Link>
                </li>
                <li>
                  <Link href="/download" className="hover:text-white transition-colors text-teal-300 font-medium inline-flex items-center gap-1.5">
                    <Smartphone className="w-3.5 h-3.5" />
                    <span>Download Android App (.apk)</span>
                  </Link>
                </li>
                <li>
                  <Link href="/login" className="hover:text-white transition-colors">
                    Sign In to Workspace
                  </Link>
                </li>
                <li>
                  <Link href="/applications" className="hover:text-white transition-colors">
                    Track Application Status
                  </Link>
                </li>
                <li>
                  <a href="#compliance" className="hover:text-white transition-colors">
                    Compliance Documents (12A/80G/FCRA)
                  </a>
                </li>
              </ul>
            </div>

            {/* Column 3: Contact & Support */}
            <div className="space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Help & Governance
              </h4>
              <ul className="space-y-2 text-sm">
                <li>
                  <a href="mailto:support@unitecare.org" className="hover:text-white transition-colors flex items-center gap-1.5">
                    <Mail className="w-3.5 h-3.5 text-teal-400" />
                    <span>support@unitecare.org</span>
                  </a>
                </li>
                <li>
                  <span className="text-xs text-slate-500 block">
                    Statutory Framework: Indian Societies Registration Act, Trusts Act, & Companies Act Sec 8
                  </span>
                </li>
                <li>
                  <span className="text-xs text-slate-500 block">
                    Disaster Grid Operations: 24/7 Monitoring
                  </span>
                </li>
              </ul>
            </div>
          </div>

          {/* Bottom Disclaimer */}
          <div className="pt-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-500">
            <p>© 2026 UniteCare Disaster Response Initiative. All statutory verification rights reserved.</p>
            <div className="flex items-center gap-6">
              <span>Security Audited</span>
              <span>Argon2id Enforced</span>
              <span>Encrypted Documents</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
