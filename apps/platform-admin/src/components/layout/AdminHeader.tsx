'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { clsx } from 'clsx';
import { Menu, ChevronRight, LogOut, Shield, Globe } from 'lucide-react';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { useLanguage } from '@/context/LanguageContext';

interface AdminHeaderProps {
  onMenuClick: () => void;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export function AdminHeader({ onMenuClick, breadcrumbs = [] }: AdminHeaderProps) {
  const { session, logout } = useAdminAuth();
  const { locale, setLocale } = useLanguage();
  const [userMenuOpen, setUserMenuOpen] = useState(false);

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
        <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs text-slate-500 min-w-0">
          {breadcrumbs.map((crumb, index) => (
            <React.Fragment key={index}>
              {index > 0 && <ChevronRight className="w-3.5 h-3.5 flex-shrink-0 text-slate-300" />}
              {crumb.href && index < breadcrumbs.length - 1 ? (
                <Link
                  href={crumb.href}
                  className="hover:text-violet-600 transition-colors truncate font-medium"
                >
                  {crumb.label}
                </Link>
              ) : (
                <span
                  className={clsx(
                    'truncate',
                    index === breadcrumbs.length - 1 ? 'text-slate-900 font-semibold' : ''
                  )}
                >
                  {crumb.label}
                </span>
              )}
            </React.Fragment>
          ))}
        </nav>
      )}

      {/* Right controls */}
      <div className="ml-auto flex items-center gap-2 sm:gap-3">
        {/* Language selector */}
        <div className="flex items-center gap-1 p-0.5 bg-slate-100 rounded-lg border border-slate-200 text-xs">
          <button
            onClick={() => setLocale('en')}
            className={clsx(
              'px-2 py-0.5 rounded text-[11px] font-semibold transition-colors',
              locale === 'en' ? 'bg-white text-violet-700 shadow-sm' : 'text-slate-500 hover:text-slate-800'
            )}
          >
            EN
          </button>
          <button
            onClick={() => setLocale('hi')}
            className={clsx(
              'px-2 py-0.5 rounded text-[11px] font-semibold transition-colors',
              locale === 'hi' ? 'bg-white text-violet-700 shadow-sm' : 'text-slate-500 hover:text-slate-800'
            )}
          >
            HI
          </button>
          <button
            onClick={() => setLocale('bn')}
            className={clsx(
              'px-2 py-0.5 rounded text-[11px] font-semibold transition-colors',
              locale === 'bn' ? 'bg-white text-violet-700 shadow-sm' : 'text-slate-500 hover:text-slate-800'
            )}
          >
            BN
          </button>
        </div>

        {/* Security badge */}
        <span className="hidden sm:inline-flex items-center gap-1.5 text-[10px] font-semibold text-violet-700 bg-violet-50 border border-violet-200/80 px-2.5 py-1 rounded-full uppercase tracking-wider">
          <Shield className="w-3 h-3 text-violet-600" />
          <span>AAL2 Active</span>
        </span>

        {/* Sign Out Button */}
        <button
          onClick={logout}
          title="Sign out of Platform Admin"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-700 hover:text-rose-600 hover:bg-rose-50 border border-slate-200 transition-colors"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Sign Out</span>
        </button>
      </div>
    </header>
  );
}