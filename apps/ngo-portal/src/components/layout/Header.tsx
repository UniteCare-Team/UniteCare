'use client';

import React from 'react';
import Link from 'next/link';
import { Menu, LogOut, User, ChevronRight, Building, Globe } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';

interface HeaderProps {
  onMenuClick: () => void;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export function Header({ onMenuClick, breadcrumbs = [] }: HeaderProps) {
  const { session, organization, logout } = useAuth();
  const { language, setLanguage } = useLanguage();

  return (
    <header className="h-16 bg-white border-b border-slate-200/80 sticky top-0 z-30 px-4 sm:px-6 flex items-center justify-between">
      {/* Left: Mobile hamburger & Breadcrumbs */}
      <div className="flex items-center gap-3">
        <button
          onClick={onMenuClick}
          className="p-2 -ml-2 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100 lg:hidden"
          aria-label="Open sidebar"
        >
          <Menu className="w-5 h-5" />
        </button>

        {/* Breadcrumb Navigation */}
        <nav aria-label="Breadcrumb" className="hidden sm:flex items-center gap-1.5 text-xs text-slate-500">
          <Link href="/" className="hover:text-slate-900 transition-colors flex items-center gap-1">
            <Building className="w-3.5 h-3.5 text-slate-400" />
            <span>HQ</span>
          </Link>
          {breadcrumbs.map((crumb, idx) => (
            <React.Fragment key={crumb.label}>
              <ChevronRight className="w-3.5 h-3.5 text-slate-400" />
              {crumb.href && idx < breadcrumbs.length - 1 ? (
                <Link href={crumb.href} className="hover:text-slate-900 transition-colors">
                  {crumb.label}
                </Link>
              ) : (
                <span className="font-semibold text-slate-900">{crumb.label}</span>
              )}
            </React.Fragment>
          ))}
        </nav>
      </div>

      {/* Right: Organization, Language & User Account Bar */}
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Language Switcher */}
        <div className="flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-lg px-2 py-1 text-xs text-slate-600">
          <Globe className="w-3.5 h-3.5 text-slate-400" />
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as any)}
            className="bg-transparent border-none text-xs font-medium text-slate-700 focus:outline-none cursor-pointer"
            aria-label="Select interface language"
          >
            <option value="en">English</option>
            <option value="hi">हिंदी (Hindi)</option>
            <option value="bn">বাংলা (Bengali)</option>
          </select>
        </div>

        {/* Organization Status Pill */}
        {organization && (
          <div className="hidden md:flex items-center gap-2 pl-3 pr-2 py-1 bg-slate-50 border border-slate-200 rounded-full text-xs">
            <span className="font-medium text-slate-700 truncate max-w-[160px]">
              {organization.name}
            </span>
            <Badge variant={organization.status as any} className="text-[10px]">
              {organization.status}
            </Badge>
          </div>
        )}

        {/* User Account / Session Profile */}
        <div className="flex items-center gap-2 pl-2">
          <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-300/80 flex items-center justify-center text-slate-600">
            <User className="w-4 h-4" />
          </div>
          <div className="hidden xl:block text-left text-xs">
            <span className="font-medium text-slate-900 block truncate max-w-[120px]">
              {session?.user_id ? `User ${session.user_id.slice(0, 8)}` : 'Administrator'}
            </span>
            <span className="text-[10px] text-slate-500 block capitalize">
              {session?.original_auth_method || 'Auth'} · {session?.assurance_level || 'AAL1'}
            </span>
          </div>
        </div>

        {/* Logout Action */}
        <Button
          variant="ghost"
          size="sm"
          onClick={logout}
          className="text-slate-500 hover:text-rose-600 hover:bg-rose-50"
          title="Sign out of current session"
        >
          <LogOut className="w-4 h-4 mr-1.5" />
          <span className="hidden sm:inline">Sign out</span>
        </Button>
      </div>
    </header>
  );
}
