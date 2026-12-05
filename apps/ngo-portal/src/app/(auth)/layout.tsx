'use client';

import React from 'react';
import Link from 'next/link';
import { ShieldCheck, Globe, ArrowLeft } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { Locale } from '@unitecare/api-client';

export default function AuthLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { language, setLanguage } = useLanguage();

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 font-sans">
      {/* Auth Navigation Header */}
      <header className="bg-slate-900 border-b border-slate-800 text-white sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link href="/" className="flex items-center gap-2.5 group">
              <div className="w-8 h-8 rounded-lg bg-teal-600 flex items-center justify-center text-white shadow-md shadow-teal-900/30 group-hover:bg-teal-500 transition-colors">
                <ShieldCheck className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="font-bold text-base tracking-tight text-white">UniteCare</span>
                  <span className="w-1.5 h-1.5 rounded-full bg-teal-400"></span>
                </div>
                <span className="text-[10px] text-slate-400 font-medium block -mt-0.5">
                  NGO Portal Authentication
                </span>
              </div>
            </Link>

            <div className="hidden sm:flex items-center ml-4 pl-4 border-l border-slate-800">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-teal-400 bg-teal-950/60 border border-teal-800/50 px-2.5 py-0.5 rounded-full">
                Secure Access
              </span>
            </div>
          </div>

          <div className="flex items-center gap-4">
            {/* Language Switcher */}
            <div className="flex items-center bg-slate-800 border border-slate-700/80 rounded-lg p-0.5 text-xs">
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

            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 hover:text-white transition-colors"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Back to Home</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Main Authentication Card Container */}
      <main className="flex-1 flex items-center justify-center p-4 sm:p-8">
        <div className="w-full max-w-xl flex justify-center">{children}</div>
      </main>

      {/* Auth Security Footer */}
      <footer className="border-t border-slate-200 bg-white py-4 px-4 text-center text-xs text-slate-500">
        <p className="max-w-2xl mx-auto leading-relaxed">
          UniteCare Enterprise Identity Architecture • Argon2id Hashing • Multi-Tenant Protection
        </p>
      </footer>
    </div>
  );
}
