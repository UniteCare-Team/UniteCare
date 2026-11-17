'use client';

import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import { usePathname } from 'next/navigation';
import type { Organization, SessionMetadata } from '@unitecare/api-client';
import { apiClient } from './api';

export interface AuthContextType {
  session: SessionMetadata | null;
  organization: Organization | null;
  isLoading: boolean;
  error: string | null;
  refreshOrganization: () => Promise<void>;
  refreshSession: () => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextType>({
  session: null,
  organization: null,
  isLoading: true,
  error: null,
  refreshOrganization: async () => {},
  refreshSession: async () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [session, setSession] = useState<SessionMetadata | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSessionAndOrg = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      // 1. Fetch current session metadata
      const sessionData = await apiClient.auth.getSession().catch(() => null);
      setSession(sessionData);

      if (sessionData) {
        // 2. Fetch authenticated administrator's organization
        const orgData = await apiClient.organizations.getMe().catch((err) => {
          console.warn('Organization profile could not be loaded:', err);
          return null;
        });
        setOrganization(orgData);
      } else {
        setOrganization(null);
      }
    } catch (err) {
      console.error('Failed to initialize session context:', err);
      setError(err instanceof Error ? err.message : 'Failed to authenticate session');
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSessionAndOrg();
  }, [fetchSessionAndOrg, pathname]);

  const refreshOrganization = useCallback(async () => {
    try {
      const orgData = await apiClient.organizations.getMe();
      setOrganization(orgData);
    } catch (err) {
      console.error('Failed to refresh organization profile:', err);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiClient.auth.logout();
    } catch (err) {
      console.warn('Logout request warning:', err);
    } finally {
      setSession(null);
      setOrganization(null);
      window.location.href = '/login';
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        session,
        organization,
        isLoading,
        error,
        refreshOrganization,
        refreshSession: fetchSessionAndOrg,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
