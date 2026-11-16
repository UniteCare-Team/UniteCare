'use client';

import React from 'react';
import Link from 'next/link';
import { Shield, Globe, CheckCircle2, Clock, LogOut, User } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { useAuth } from '@/lib/auth-context';
import { Locale } from '@unitecare/api-client';

interface OnboardingHeaderProps {
  lastSavedAt?: Date | null;
  isSavingDraft?: boolean;
}

export function OnboardingHeader({ lastSavedAt, isSavingDraft }: OnboardingHeaderProps) {
  const { t, language, setLanguage } = useLanguage();
  const { session, logout } = useAuth();

  const handleLanguageChange = (newLang: Locale) => {
    setLanguage(newLang);
  };

  return (
    <header className="bg-slate-900 border-b border-slate-800 text-white sticky top-0 z-40 shadow-sm">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
        {/* Left: Brand & Portal Badge */}
        <div className="flex items-center gap-3">
          <Link href="/" className="flex items-center gap-2.5 group">
            <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center text-white shadow-md shadow-teal-900/30 group-hover:bg-teal-500 transition-colors">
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

          <div className="hidden md:flex items-center ml-4 pl-4 border-l border-slate-800">
            <span className="text-xs font-semibold uppercase tracking-wider text-teal-400 bg-teal-950/70 border border-teal-800/60 px-2.5 py-0.5 rounded-full">
              NGO Onboarding
            </span>
          </div>
        </div>

        {/* Right: Autosave status, Language switcher & Session account */}
        <div className="flex items-center gap-3 sm:gap-4">
          {/* Draft Save Status Pill */}
          {isSavingDraft ? (
            <div className="hidden sm:flex items-center gap-1.5 text-xs text-amber-400 bg-amber-950/50 border border-amber-800/60 px-2.5 py-1 rounded-full">
              <Clock className="w-3.5 h-3.5 animate-spin" />
              <span>{(t as any).draft_saving || 'Saving draft...'}</span>
            </div>
          ) : lastSavedAt ? (
            <div className="hidden sm:flex items-center gap-1.5 text-xs text-emerald-400 bg-emerald-950/50 border border-emerald-800/60 px-2.5 py-1 rounded-full">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>
                {(t as any).draft_saved_at || 'Saved at'}{' '}
                {lastSavedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
              </span>
            </div>
          ) : null}

          {/* Language Switcher Buttons */}
          <div className="flex items-center bg-slate-800 border border-slate-700/80 rounded-lg p-0.5 text-xs">
            <div className="px-1.5 text-slate-400 hidden xs:block">
              <Globe className="w-3.5 h-3.5" />
            </div>
            <button
              type="button"
              onClick={() => handleLanguageChange('en')}
              className={`px-2 py-1 rounded font-medium transition-all ${
                language === 'en'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              EN
            </button>
            <button
              type="button"
              onClick={() => handleLanguageChange('hi')}
              className={`px-2 py-1 rounded font-medium transition-all ${
                language === 'hi'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              HI
            </button>
            <button
              type="button"
              onClick={() => handleLanguageChange('bn')}
              className={`px-2 py-1 rounded font-medium transition-all ${
                language === 'bn'
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:text-white'
              }`}
            >
              BN
            </button>
          </div>

          {/* User Session or Login link */}
          {session ? (
            <div className="flex items-center gap-2 pl-2 border-l border-slate-800">
              <div className="w-7 h-7 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-slate-300">
                <User className="w-3.5 h-3.5" />
              </div>
              <button
                type="button"
                onClick={() => logout()}
                className="text-xs text-slate-400 hover:text-rose-400 transition-colors flex items-center gap-1 p-1"
                title="Sign Out"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="text-xs font-semibold text-teal-400 hover:text-teal-300 transition-colors pl-2 border-l border-slate-800"
            >
              {t.sign_in || 'Sign In'}
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
