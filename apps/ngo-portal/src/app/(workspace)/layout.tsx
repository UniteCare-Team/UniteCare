'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter, usePathname } from 'next/navigation';
import { Sidebar } from '@/components/Sidebar';
import { Header } from '@/components/Header';
import { OfficerWorkspaceProvider } from '@/lib/officer-context';
import { useAuth } from '@/lib/auth-context';
import {
  isRouteAuthorizedForRoles,
  resolveAuthorizedWorkspaceHome,
} from '@/lib/route-policy';
import {
  ShieldAlert,
  ShieldCheck,
  Clock,
  LogOut,
  Loader2,
  FileText,
  ArrowRight,
  CheckCircle2,
} from 'lucide-react';

export default function WorkspaceLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const rawPathname = usePathname();
  const pathname = rawPathname || '/overview';
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const {
    isLoading,
    isAuthenticated,
    isApprovedNgoUser,
    isPendingActivation,
    isApplicant,
    isSuspendedOrDeactivated,
    organization,
    dashboard,
    logout,
  } = useAuth();

  const resolvedRoles = dashboard?.user?.roles ?? [];
  const hasResolvedRoles = resolvedRoles.length > 0;
  const authorizedHome = hasResolvedRoles
    ? resolveAuthorizedWorkspaceHome(resolvedRoles)
    : '/overview';
  const isRouteUnauthorized =
    hasResolvedRoles &&
    isAuthenticated &&
    !isApplicant &&
    isApprovedNgoUser &&
    (!isRouteAuthorizedForRoles(pathname, resolvedRoles) ||
      (pathname === '/overview' && authorizedHome === '/officer/overview'));

  useEffect(() => {
    if (!isLoading) {
      if (!isAuthenticated) {
        const redirectParam = encodeURIComponent(pathname);
        router.replace(`/login?redirect=${redirectParam}`);
      } else if (isApplicant) {
        // Applicants have no operational workspace access; redirect to application tracking
        router.replace('/applications');
      } else if (isRouteUnauthorized) {
        router.replace(authorizedHome);
      }
    }
  }, [
    isLoading,
    isAuthenticated,
    isApplicant,
    isRouteUnauthorized,
    authorizedHome,
    pathname,
    router,
  ]);

  // 1. Prevent protected content flashing during session resolution
  if (isLoading) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-6 text-center font-sans"
      >
        <Loader2 className="w-10 h-10 text-teal-600 animate-spin mb-4" />
        <span className="sr-only">Loading</span>
        <h2 className="text-base font-semibold text-slate-800">Verifying Workspace Authorization</h2>
        <p className="text-xs text-slate-500 mt-1 max-w-sm">
          Validating statutory credentials and organization scoping with UniteCare identity service...
        </p>
      </div>
    );
  }

  // 2. Unauthenticated visitor handling
  if (!isAuthenticated) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-6 text-center font-sans"
      >
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin mb-3" />
        <p className="text-sm font-semibold text-slate-700">Redirecting to sign-in...</p>
      </div>
    );
  }

  // 3. Applicant visitor handling (redirecting)
  if (isApplicant) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-6 text-center font-sans"
      >
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin mb-3" />
        <p className="text-sm font-semibold text-slate-700">
          Redirecting to applicant onboarding status...
        </p>
      </div>
    );
  }

  const orgName = organization?.display_name || organization?.name || 'Organization';
  const statusText = organization?.status || 'inactive';

  // 4. Approved-but-pending-activation NGOs see activation/instructions experience rather than operational dashboard
  if (isPendingActivation) {
    return (
      <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center p-4 font-sans">
        <div className="w-full max-w-xl bg-white rounded-2xl border border-amber-200 shadow-xl overflow-hidden text-center">
          <div className="bg-amber-50 border-b border-amber-100 p-6 flex flex-col items-center">
            <div className="w-14 h-14 rounded-2xl bg-amber-100 text-amber-600 flex items-center justify-center mb-3 shadow-inner">
              <Clock className="w-8 h-8" />
            </div>
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-100/80 border border-amber-200 text-amber-900 text-[11px] font-semibold mb-2">
              <ShieldCheck className="w-3.5 h-3.5 text-amber-700" />
              <span>Platform Admin Approved</span>
            </div>
            <h1 className="text-lg font-bold text-slate-900">Organization Pending Activation</h1>
            <p className="text-xs text-slate-600 mt-1 max-w-md">
              The application for <strong className="text-slate-800">{orgName}</strong> is verified and approved. Final statutory activation is underway.
            </p>
          </div>

          <div className="p-6 space-y-4 text-xs text-slate-600 text-left">
            <div className="p-4 bg-slate-50 rounded-xl border border-slate-200 space-y-2.5">
              <p className="font-semibold text-slate-800">Statutory Onboarding Progress:</p>
              <div className="space-y-2">
                <div className="flex items-start gap-2 text-slate-700">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-medium text-slate-900">1. Legal Verification Review:</span> Completed by Platform Administration.
                  </div>
                </div>
                <div className="flex items-start gap-2 text-slate-700">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-medium text-slate-900">2. Compliance & Registration:</span> Verified against Indian Societies/Trust registry.
                  </div>
                </div>
                <div className="flex items-start gap-2 text-amber-800">
                  <Clock className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-medium text-amber-950">3. Network Activation:</span> Organization account is being initialized on the disaster grid.
                  </div>
                </div>
              </div>
            </div>

            <p className="text-slate-500 leading-relaxed">
              Operational workspace features (Branch Management, Inventory, Governance Policies, and Co-Ownership) will unlock automatically as soon as final network activation is complete.
            </p>

            <div className="pt-2 flex flex-col sm:flex-row gap-3">
              <Link
                href="/applications"
                className="flex-1 inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs rounded-lg transition-colors shadow-sm"
              >
                <FileText className="w-4 h-4" />
                <span>View Application & Tracking</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
              <button
                type="button"
                onClick={() => logout()}
                className="inline-flex items-center justify-center gap-1.5 py-2.5 px-4 border border-slate-300 hover:bg-slate-100 text-slate-700 font-semibold text-xs rounded-lg transition-colors"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign Out</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 5. Suspended, deactivated, closed, or restricted organization handling
  if (isSuspendedOrDeactivated) {
    return (
      <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center p-4 font-sans">
        <div className="w-full max-w-lg bg-white rounded-2xl border border-rose-200 shadow-xl overflow-hidden text-center">
          <div className="bg-rose-50 border-b border-rose-100 p-6 flex flex-col items-center">
            <div className="w-14 h-14 rounded-2xl bg-rose-100 text-rose-600 flex items-center justify-center mb-3 shadow-inner">
              <ShieldAlert className="w-8 h-8" />
            </div>
            <h1 className="text-lg font-bold text-rose-950">Workspace Access Restricted</h1>
            <p className="text-xs text-rose-800 mt-1">
              Organization account status is <strong className="uppercase">{statusText}</strong>
            </p>
          </div>

          <div className="p-6 space-y-4 text-xs text-slate-600 text-left">
            <p>
              Administrative access for <strong className="text-slate-900">{orgName}</strong> has been
              restricted or deactivated by UniteCare Platform Administration.
            </p>
            <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-1">
              <p className="font-semibold text-slate-800">Operational Policy Notice:</p>
              <p>• Branch management and resources are temporarily inaccessible.</p>
              <p>• Administrator roles and governance actions are frozen.</p>
              <p>
                • For assistance or appeals, contact{' '}
                <a href="mailto:support@unitecare.org" className="text-teal-700 underline font-medium">
                  support@unitecare.org
                </a>
              </p>
            </div>

            <div className="pt-2">
              <button
                type="button"
                onClick={() => logout()}
                className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-slate-900 hover:bg-slate-800 text-white font-semibold text-xs rounded-lg transition-colors shadow-sm"
              >
                <LogOut className="w-4 h-4" />
                <span>Sign Out of Restricted Account</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 6. Unknown, unrecognized, or non-approved status (FAIL CLOSED)
  if (!isApprovedNgoUser) {
    return (
      <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center p-4 font-sans">
        <div className="w-full max-w-lg bg-white rounded-2xl border border-amber-200 shadow-xl overflow-hidden text-center">
          <div className="bg-amber-50 border-b border-amber-100 p-6 flex flex-col items-center">
            <div className="w-14 h-14 rounded-2xl bg-amber-100 text-amber-600 flex items-center justify-center mb-3 shadow-inner">
              <ShieldAlert className="w-8 h-8" />
            </div>
            <h1 className="text-lg font-bold text-slate-900">Unapproved Account Standing</h1>
            <p className="text-xs text-slate-600 mt-1">
              Organization status: <strong className="uppercase">{statusText}</strong>
            </p>
          </div>

          <div className="p-6 space-y-4 text-xs text-slate-600 text-left">
            <p>
              Your account for <strong className="text-slate-900">{orgName}</strong> is not in an active operational state. Access to operational features has failed closed for security.
            </p>
            <div className="pt-2">
              <button
                type="button"
                onClick={() => logout()}
                className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-slate-900 hover:bg-slate-800 text-white font-semibold text-xs rounded-lg transition-colors shadow-sm"
              >
                <LogOut className="w-4 h-4" />
                <span>Sign Out</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 6b. Role-based route guard (prevent direct URL access to unauthorized workspace modules)
  if (isRouteUnauthorized) {
    return (
      <div
        role="status"
        aria-live="polite"
        data-testid="workspace-route-redirecting"
        className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-6 text-center font-sans"
      >
        <Loader2 className="w-8 h-8 text-teal-600 animate-spin mb-3" />
        <p className="text-sm font-semibold text-slate-700">
          Redirecting to your authorized workspace...
        </p>
      </div>
    );
  }

  // 7. Approved and active NGO workspace (with responsive mobile navigation drawer)
  const isOfficerRoute = Boolean(pathname && pathname.startsWith('/officer'));
  const workspaceContent = (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex font-sans antialiased">
      {/* Desktop persistent sidebar */}
      <div className="hidden lg:flex">
        <Sidebar />
      </div>

      {/* Mobile slide-over navigation drawer */}
      {mobileMenuOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="NGO Navigation Menu"
          className="fixed inset-0 z-50 lg:hidden flex"
        >
          <div
            className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-10 flex">
            <Sidebar
              showCloseButton
              onClose={() => setMobileMenuOpen(false)}
              onNavigate={() => setMobileMenuOpen(false)}
            />
          </div>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <Header onOpenMobileMenu={() => setMobileMenuOpen(true)} />
        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-y-auto">{children}</main>
      </div>
    </div>
  );

  return isOfficerRoute ? (
    <OfficerWorkspaceProvider>{workspaceContent}</OfficerWorkspaceProvider>
  ) : (
    workspaceContent
  );
}
