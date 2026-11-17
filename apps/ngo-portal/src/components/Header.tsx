'use client';

import React from 'react';
import Link from 'next/link';
import { useAuth } from '@/lib/auth-context';
import { ShieldCheck, LogOut, LogIn, Building2 } from 'lucide-react';

export function Header() {
  const { session, organization, logout } = useAuth();

  const orgTitle = organization?.display_name || organization?.name || 'NGO Workspace';
  const userLabel = session?.user_id ? `User ${session.user_id.slice(0, 8)}` : 'Guest';

  return (
    <header className="h-16 bg-white border-b border-slate-200 px-8 flex items-center justify-between sticky top-0 z-20">
      <div className="flex items-center space-x-4">
        <div className="flex items-center space-x-2 px-3 py-1.5 bg-slate-100 rounded-md border border-slate-300 text-sm font-medium text-slate-800">
          <Building2 className="w-4 h-4 text-slate-500" />
          <span className="font-semibold">{orgTitle}</span>
        </div>
        {organization?.verification_status && (
          <span className="text-xs px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-700 border border-teal-200 font-medium capitalize">
            {organization.verification_status}
          </span>
        )}
      </div>

      <div className="flex items-center space-x-4">
        {session ? (
          <>
            <div className="text-right">
              <p className="text-sm font-semibold text-slate-800 leading-tight">{userLabel}</p>
              <div className="flex items-center justify-end space-x-1 mt-0.5">
                <ShieldCheck className="w-3 h-3 text-teal-600" />
                <p className="text-xs text-slate-500 font-medium uppercase">
                  {session.assurance_level}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-600 hover:text-rose-600 hover:border-rose-200 hover:bg-rose-50 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Sign out</span>
            </button>
          </>
        ) : (
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold transition-colors"
          >
            <LogIn className="w-3.5 h-3.5" />
            <span>Sign in</span>
          </Link>
        )}
      </div>
    </header>
  );
}

