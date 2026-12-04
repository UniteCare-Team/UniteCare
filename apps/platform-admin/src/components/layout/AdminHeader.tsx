'use client';

import React from 'react';
import Link from 'next/link';
import { clsx } from 'clsx';
import { Menu, ChevronRight, Globe } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import type { Locale } from '@unitecare/api-client';

interface AdminHeaderProps {
  onMenuClick: () => void;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export function AdminHeader({ onMenuClick, breadcrumbs = [] }: AdminHeaderProps) {
  const { locale, setLocale, t } = useLanguage();

  return (
    <header className="h-14 bg-white border-b border-slate-200 flex items-center px-4 sm:px-6 gap-3 sticky top-0 z-30">
      {/* Mobile menu toggle */}
      <button
        onClick={onMenuClick}
        className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 transition-colors lg:hidden"
        aria-label="Open navigation"
      >
        <Menu className="w-5 h-5" />
      </button>

      {/* Breadcrumbs */}
      {breadcrumbs.length > 0 && (
        <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-xs text-slate-500 min-w-0">
          {breadcrumbs.map((crumb, index) => (
            <React.Fragment key={index}>
              {index > 0 && <ChevronRight className="w-3 h-3 flex-shrink-0 text-slate-300" />}
              {crumb.href && index < breadcrumbs.length - 1 ? (
                <Link
                  href={crumb.href}
                  className="hover:text-slate-800 transition-colors truncate"
                >
                  {crumb.label}
                </Link>
              ) : (
                <span
                  className={clsx(
                    'truncate',
                    index === breadcrumbs.length - 1 ? 'text-slate-800 font-medium' : ''
                  )}
                >
                  {crumb.label}
                </span>
              )}
            </React.Fragment>
          ))}
        </nav>
      )}

      {/* Right side: language selector + admin badge */}
      <div className="ml-auto flex items-center gap-2.5">
        <div
          role="group"
          aria-label={t.language}
          className="flex items-center bg-slate-100 border border-slate-200 rounded-lg p-0.5 text-[11px]"
        >
          <span className="px-1 text-slate-400 hidden sm:inline-flex">
            <Globe className="w-3 h-3" />
          </span>
          {(['en', 'hi', 'bn'] as Locale[]).map((lang) => (
            <button
              key={lang}
              type="button"
              aria-pressed={locale === lang}
              onClick={() => setLocale(lang)}
              className={clsx(
                'px-2 py-0.5 rounded font-semibold uppercase transition-colors',
                locale === lang
                  ? 'bg-violet-600 text-white shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              )}
            >
              {lang}
            </button>
          ))}
        </div>

        <span className="hidden sm:inline-flex items-center gap-1.5 text-[10px] font-semibold text-violet-600 bg-violet-50 border border-violet-200/80 px-2 py-0.5 rounded-full uppercase tracking-wider">
          <span className="w-1.5 h-1.5 rounded-full bg-violet-500" />
          {t.admin_portal_title}
        </span>
      </div>
    </header>
  );
}
