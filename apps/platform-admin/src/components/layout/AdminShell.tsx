'use client';

import React, { useState, useEffect } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { ShieldAlert, ShieldCheck, RefreshCw, LogOut } from 'lucide-react';
import { AdminSidebar } from './AdminSidebar';
import { AdminHeader } from './AdminHeader';
import { useAdminAuth } from '@/lib/admin-auth-context';

interface AdminShellProps {
  children: React.ReactNode;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export function AdminShell({ children, breadcrumbs = [] }: AdminShellProps) {
  const router = useRouter();
  const pathname = usePathname();
  const { session, isPlatformAdmin, isLoading, accessDenied, bootstrapAvailable, logout } = useAdminAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    if (!isLoading && !session) {
      if (bootstrapAvailable === true) {
        router.replace('/setup');
      } else {
        const dest = pathname && pathname !== '/' ? `/login?returnUrl=${encodeURIComponent(pathname)}` : '/login';
        router.replace(dest);
      }
    }
  }, [isLoading, session, bootstrapAvailable, pathname, router]);

  // Loading state: do NOT expose protected content or layout before session verification
  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-900 flex flex-col items-center justify-center p-4">
        <div className="w-12 h-12 rounded-xl bg-violet-600/20 border border-violet-500/30 flex items-center justify-center mb-4 animate-pulse">
          <ShieldCheck className="w-6 h-6 text-violet-400" />
        </div>
        <p className="text-white text-sm font-semibold tracking-wide">Verifying Platform Admin Session</p>
        <p className="text-slate-400 text-xs mt-1">Checking authentication and assurance level...</p>
        <div className="mt-6 flex items-center gap-2 text-violet-400 text-xs font-medium">
          <RefreshCw className="w-3.5 h-3.5 animate-spin" />
          <span>Securing administrative gateway...</span>
        </div>
      </div>
    );
  }

  // Not authenticated: render nothing while redirecting to login/setup
  if (!session) {
    return null;
  }

  // Authenticated but lacking Platform Admin privileges: strictly 403 Forbidden
  if (accessDenied || !isPlatformAdmin) {
    return (
      <div className="min-h-screen bg-slate-900 flex flex-col items-center justify-center p-4">
        <div className="max-w-md w-full bg-slate-800/80 border border-rose-500/30 rounded-2xl p-6 text-center shadow-xl">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-rose-500/10 border border-rose-500/20 flex items-center justify-center mb-4">
            <ShieldAlert className="w-8 h-8 text-rose-400" />
          </div>
          <span className="text-[11px] font-bold text-rose-400 uppercase tracking-widest bg-rose-500/10 px-2.5 py-1 rounded-full">
            403 Forbidden
          </span>
          <h2 className="text-lg font-bold text-white mt-3">Access Denied</h2>
          <p className="text-xs text-slate-300 mt-2 leading-relaxed">
            Your account ({session.user_id}) does not hold the mandatory <span className="text-white font-mono font-semibold">PLATFORM_ADMIN</span> capability role or lacks verified AAL2 MFA assurance.
          </p>
          <p className="text-[11px] text-slate-400 mt-2">
            Ordinary users, volunteers, and NGO administrators cannot access the central Platform Admin ecosystem.
          </p>
          <div className="mt-6 flex justify-center">
            <button
              onClick={() => logout()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-700 hover:bg-slate-600 text-white text-xs font-semibold transition-colors"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign Out & Switch Account</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Authenticated & Authorized Platform Administrator: render authenticated layout
  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans antialiased text-slate-900">
      {/* Sidebar */}
      <AdminSidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      {/* Main workspace */}
      <div className="lg:pl-64 flex-1 flex flex-col min-w-0">
        <AdminHeader onMenuClick={() => setSidebarOpen(true)} breadcrumbs={breadcrumbs} />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
