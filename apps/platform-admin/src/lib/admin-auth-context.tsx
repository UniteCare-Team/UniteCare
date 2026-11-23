'use client';

import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { usePathname } from 'next/navigation';
import type { SessionMetadata } from '@unitecare/api-client';
import { ForbiddenError } from '@unitecare/api-client';
import { adminApiClient } from './admin-api';

interface AdminAuthContextType {
  session: SessionMetadata | null;
  isPlatformAdmin: boolean;
  isLoading: boolean;
  error: string | null;
  accessDenied: boolean;
  bootstrapAvailable: boolean | null;
  bootstrapReason: string | null;
  refreshSession: () => Promise<void>;
  logout: () => Promise<void>;
}

const AdminAuthContext = createContext<AdminAuthContextType>({
  session: null,
  isPlatformAdmin: false,
  isLoading: true,
  error: null,
  accessDenied: false,
  bootstrapAvailable: null,
  bootstrapReason: null,
  refreshSession: async () => {},
  logout: async () => {},
});

/**
 * AdminAuthProvider enforces that only PLATFORM_ADMIN role users can access
 * this application. The admin status is confirmed by probing the admin-only
 * /api/v1/lifecycle/admin/overview endpoint: a 200 response confirms admin
 * access, a 403 means insufficient role.
 *
 * It also probes first-time bootstrap availability when no session exists,
 * allowing the UI to direct initial administrators to first-time setup safely.
 *
 * Backend authorization is mandatory and enforced server-side. The frontend
 * check is an additional UX gate, not a security boundary.
 */
export function AdminAuthProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [session, setSession] = useState<SessionMetadata | null>(null);
  const [isPlatformAdmin, setIsPlatformAdmin] = useState(false);
  const [accessDenied, setAccessDenied] = useState(false);
  const [bootstrapAvailable, setBootstrapAvailable] = useState<boolean | null>(null);
  const [bootstrapReason, setBootstrapReason] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSessionAndVerifyAdmin = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    setAccessDenied(false);
    try {
      // 1. Fetch current session
      const sessionData = await adminApiClient.auth.getSession().catch(() => null);
      setSession(sessionData);

      if (!sessionData) {
        setIsPlatformAdmin(false);
        // Check if platform requires first-time bootstrap
        try {
          const bootStatus = await adminApiClient.auth.getBootstrapStatus();
          setBootstrapAvailable(Boolean(bootStatus.bootstrap_available));
          setBootstrapReason(bootStatus.reason || null);
        } catch {
          setBootstrapAvailable(false);
          setBootstrapReason(null);
        }
        return;
      }

      // 2. Verify platform admin role by probing the admin-only endpoint.
      //    Backend enforces authorization independently on every request.
      try {
        await adminApiClient.lifecycle.getAdminOverview();
        setIsPlatformAdmin(true);
        setBootstrapAvailable(false);
      } catch (err: any) {
        if (
          err instanceof ForbiddenError ||
          err?.status === 403 ||
          err?.statusCode === 403 ||
          err?.name === 'ForbiddenError' ||
          String(err?.message || '').includes('403')
        ) {
          setIsPlatformAdmin(false);
          setAccessDenied(true);
        } else {
          setIsPlatformAdmin(false);
          console.warn('Admin overview probe encountered non-403 error:', err);
        }
      }
    } catch (err) {
      console.error('Failed to initialize admin session context:', err);
      setError(err instanceof Error ? err.message : 'Failed to authenticate session');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSessionAndVerifyAdmin();
  }, [fetchSessionAndVerifyAdmin, pathname]);

  const logout = useCallback(async () => {
    try {
      await adminApiClient.auth.logout();
    } catch (err) {
      console.warn('Logout request warning:', err);
    } finally {
      setSession(null);
      setIsPlatformAdmin(false);
      setAccessDenied(false);
      window.location.href = '/login';
    }
  }, []);

  return (
    <AdminAuthContext.Provider
      value={{
        session,
        isPlatformAdmin,
        isLoading,
        error,
        accessDenied,
        bootstrapAvailable,
        bootstrapReason,
        refreshSession: fetchSessionAndVerifyAdmin,
        logout,
      }}
    >
      {children}
    </AdminAuthContext.Provider>
  );
}

export function useAdminAuth() {
  const context = useContext(AdminAuthContext);
  if (!context) {
    throw new Error('useAdminAuth must be used within an AdminAuthProvider');
  }
  return context;
}
