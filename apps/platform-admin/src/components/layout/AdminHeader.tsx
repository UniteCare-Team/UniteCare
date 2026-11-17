'use client';

import React from 'react';
import Link from 'next/link';
import { clsx } from 'clsx';
import { Menu, ChevronRight } from 'lucide-react';

interface AdminHeaderProps {
  onMenuClick: () => void;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export function AdminHeader({ onMenuClick, breadcrumbs = [] }: AdminHeaderProps) {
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

      {/* Right side: admin badge */}
      <div className="ml-auto flex items-center gap-2">
        <span className="hidden sm:inline-flex items-center gap-1.5 text-[10px] font-semibold text-violet-600 bg-violet-50 border border-violet-200/80 px-2 py-0.5 rounded-full uppercase tracking-wider">
          <span className="w-1.5 h-1.5 rounded-full bg-violet-500" />
          Platform Admin
        </span>
      </div>
    </header>
  );
}
