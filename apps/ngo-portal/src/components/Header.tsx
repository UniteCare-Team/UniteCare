'use client';

import React from 'react';
import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';
import { useLanguage, type Locale } from '@/context/LanguageContext';
import { ShieldCheck, LogOut, LogIn, Building2, Menu, Globe } from 'lucide-react';

export interface HeaderProps {
  onOpenMobileMenu?: () => void;
}

export function Header({ onOpenMobileMenu }: HeaderProps = {}) {
  const { session, organization, dashboard, logout } = useAuth();
  const { locale, setLocale, t } = useLanguage();

  const orgTitle = organization?.display_name || organization?.name || t.nav_workspace || 'NGO Workspace';
  const userLabel =
    dashboard?.user?.full_name ||
    (session?.user_id ? `User ${session.user_id.slice(0, 8)}` : 'Guest');
  const userSubLabel = dashboard?.user?.email || session?.assurance_level;

  return (
    <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-8 flex items-center justify-between gap-2 sticky top-0 z-20">
      <div className="flex items-center space-x-2 sm:space-x-4 min-w-0">
        {onOpenMobileMenu && (
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="lg:hidden p-2 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-100 transition-colors"
          >
            <Menu className="w-5 h-5" />
          </button>
        )}
        <div className="flex items-center space-x-2 px-3 py-1.5 bg-slate-100 rounded-md border border-slate-300 text-sm font-medium text-slate-800 truncate">
          <Building2 className="w-4 h-4 text-slate-500 shrink-0" />
          <span className="font-semibold truncate">{orgTitle}</span>
        </div>
        {organization?.verification_status && (
          <span className="hidden sm:inline-flex text-xs px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-700 border border-teal-200 font-medium capitalize shrink-0">
            {organization.verification_status === 'verified'
              ? t.verified || 'verified'
              : organization.verification_status}
          </span>
        )}
      </div>

      <div className="flex items-center space-x-2 sm:space-x-3 shrink-0">
        {/* Consistent Multilingual Selector (EN / HI / BN) */}
        <div
          role="group"
          aria-label={t.language || 'Language'}
          data-testid="workspace-language-switcher"
          className="flex items-center bg-slate-100 border border-slate-200 rounded-lg p-0.5 text-[11px] sm:text-xs"
        >
          <span className="px-1.5 text-slate-400 hidden md:inline-flex">
            <Globe className="w-3.5 h-3.5" />
          </span>
          {(['en', 'hi', 'bn'] as Locale[]).map((lang) => (
            <button
              key={lang}
              type="button"
              data-testid={`lang-btn-${lang}`}
              aria-pressed={locale === lang}
              onClick={() => setLocale(lang)}
              className={`px-2 py-1 rounded font-semibold uppercase transition-all ${
                locale === lang
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {lang}
            </button>
          ))}
        </div>

        {session ? (
          <>
            <div className="text-right hidden sm:block pl-1">
              <p className="text-sm font-semibold text-slate-800 leading-tight">{userLabel}</p>
              <div className="flex items-center justify-end space-x-1 mt-0.5">
                <ShieldCheck className="w-3 h-3 text-teal-600" />
                <p className="text-xs text-slate-500 font-medium">{userSubLabel}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-600 hover:text-rose-600 hover:border-rose-200 hover:bg-rose-50 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>{t.sign_out || 'Sign out'}</span>
            </button>
          </>
        ) : (
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold transition-colors"
          >
            <LogIn className="w-3.5 h-3.5" />
            <span>{t.sign_in || 'Sign in'}</span>
          </Link>
        )}
      </div>
    </header>
  );
}

