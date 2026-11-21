'use client';

import React, { createContext, useContext, useEffect, useState, useCallback, useMemo } from 'react';
import { usePathname } from 'next/navigation';
import type {
  Organization,
  SessionMetadata,
  OnboardingApplicationSummary,
  ApplicationStatus,
} from '@unitecare/api-client';
import { apiClient } from './api';

export interface AuthContextType {
  session: SessionMetadata | null;
  organization: Organization | null;
  applications?: OnboardingApplicationSummary[];
  applicationStatus?: ApplicationStatus | null;
  isLoading: boolean;
  error: string | null;
  isAuthenticated?: boolean;
  isApprovedNgoUser?: boolean;
  isPendingActivation?: boolean;
  isApplicant?: boolean;
  isSuspendedOrDeactivated?: boolean;
  refreshOrganization: () => Promise<void>;
  refreshSession: () => Promise<{
    session: SessionMetadata | null;
    organization: Organization | null;
    applications: OnboardingApplicationSummary[];
    applicationStatus: ApplicationStatus | null;
  } | void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextType>({
  session: null,
  organization: null,
  applications: [],
  applicationStatus: null,
  isLoading: true,
  error: null,
  isAuthenticated: false,
  isApprovedNgoUser: false,
  isPendingActivation: false,
  isApplicant: false,
  isSuspendedOrDeactivated: false,
  refreshOrganization: async () => {},
  refreshSession: async () => ({
    session: null,
    organization: null,
    applications: [],
    applicationStatus: null,
  }),
  logout: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [session, setSession] = useState<SessionMetadata | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [applications, setApplications] = useState<OnboardingApplicationSummary[]>([]);
  const [applicationStatus, setApplicationStatus] = useState<ApplicationStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSessionAndOrg = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    let resolvedSession: SessionMetadata | null = null;
    let resolvedOrg: Organization | null = null;
    let resolvedApps: OnboardingApplicationSummary[] = [];
    let resolvedStatus: ApplicationStatus | null = null;

    try {
      // 1. Authoritative Backend Session Verification
      try {
        const sessionData = await apiClient.auth.getSession();
        if (sessionData && sessionData.session_id) {
          resolvedSession = sessionData;
        }
      } catch (sessionErr: any) {
        // 401 or null indicates unauthenticated state
        resolvedSession = null;
      }

      setSession(resolvedSession);

      if (resolvedSession) {
        // 2. Fetch Organization Profile & Capabilities
        try {
          const orgData = await apiClient.organizations.getMe();
          if (orgData && orgData.id) {
            resolvedOrg = orgData;
          }
        } catch (orgErr: any) {
          // 403 Forbidden indicates user has no active organization role grant (e.g. applicant)
          resolvedOrg = null;
        }
        setOrganization(resolvedOrg);

        // 3. If no organization was returned or organization is pending, check applicant onboarding status
        if (!resolvedOrg || resolvedOrg.status === 'pending' || resolvedOrg.status === 'pending_activation') {
          try {
            const myApps = await apiClient.listMyApplications();
            if (Array.isArray(myApps)) {
              resolvedApps = myApps;
              if (myApps.length > 0) {
                resolvedStatus = myApps[0].status;
              }
            }
          } catch (appsErr) {
            resolvedApps = [];
            resolvedStatus = null;
          }
          setApplications(resolvedApps);
          setApplicationStatus(resolvedStatus);
        } else {
          setApplications([]);
          setApplicationStatus(null);
        }
      } else {
        // Unauthenticated -> clear all organization and application state
        setOrganization(null);
        setApplications([]);
        setApplicationStatus(null);
      }
    } catch (err: any) {
      console.error('Failed to initialize session context:', err);
      setError(err instanceof Error ? err.message : 'Failed to authenticate session');
      // Fail closed on error
      resolvedSession = null;
      resolvedOrg = null;
      resolvedApps = [];
      resolvedStatus = null;
      setSession(null);
      setOrganization(null);
      setApplications([]);
      setApplicationStatus(null);
    } finally {
      setIsLoading(false);
    }

    return {
      session: resolvedSession,
      organization: resolvedOrg,
      applications: resolvedApps,
      applicationStatus: resolvedStatus,
    };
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
      setOrganization(null);
    }
  }, []);

  const logout = useCallback(async () => {
    setIsLoading(true);
    try {
      await apiClient.auth.logout();
    } catch (err) {
      console.warn('Logout request warning:', err);
    } finally {
      setSession(null);
      setOrganization(null);
      setApplications([]);
      setApplicationStatus(null);
      setIsLoading(false);
      window.location.href = '/login';
    }
  }, []);

  // Authoritative status flags
  const rawAccountStatus = (session as { account_status?: string } | null)?.account_status;
  const isAuthenticated = Boolean(session && session.session_id);
  const isApprovedNgoUser = Boolean(
    session &&
      organization &&
      organization.status === 'active' &&
      (!rawAccountStatus || rawAccountStatus === 'active')
  );
  const isPendingActivation = Boolean(
    session &&
      organization &&
      (organization.status === 'pending_activation' || organization.status === 'pending')
  );
  const isApplicant = Boolean(session && !organization);
  const isSuspendedOrDeactivated = Boolean(
    session &&
      ((organization &&
        (organization.status === 'suspended' ||
          organization.status === 'inactive' ||
          organization.status === 'closed' ||
          organization.status === 'deactivated' ||
          organization.status === 'standby')) ||
        (rawAccountStatus &&
          (rawAccountStatus === 'suspended' ||
            rawAccountStatus === 'deactivated' ||
            rawAccountStatus === 'banned' ||
            rawAccountStatus === 'restricted')))
  );

  const contextValue = useMemo<AuthContextType>(
    () => ({
      session,
      organization,
      applications,
      applicationStatus,
      isLoading,
      error,
      isAuthenticated,
      isApprovedNgoUser,
      isPendingActivation,
      isApplicant,
      isSuspendedOrDeactivated,
      refreshOrganization,
      refreshSession: fetchSessionAndOrg,
      logout,
    }),
    [
      session,
      organization,
      applications,
      applicationStatus,
      isLoading,
      error,
      isAuthenticated,
      isApprovedNgoUser,
      isPendingActivation,
      isApplicant,
      isSuspendedOrDeactivated,
      refreshOrganization,
      fetchSessionAndOrg,
      logout,
    ]
  );

  return <AuthContext.Provider value={contextValue}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
