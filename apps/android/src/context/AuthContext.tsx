/**
 * Authentication, Session & Backend-Authoritative Capability Context.
 */

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { UnauthorizedError } from '@unitecare/api-client';
import { MobileAuthService } from '../services/auth';
import {
  selectAuthorizedCapability,
  type MobileCapability,
  type ResolvedUserCapabilities,
} from '../services/capabilities';
import {
  ExpoSecureSessionStorage,
  type SecureSessionStorage,
} from '../storage/secureSessionStorage';

export type AuthPhase =
  | 'bootstrapping'
  | 'unauthenticated'
  | 'authenticated'
  | 'session_expired';

export interface AuthContextValue {
  phase: AuthPhase;
  authService: MobileAuthService;
  user: ResolvedUserCapabilities | null;
  activeCapability: MobileCapability | null;
  refreshing: boolean;
  lastError: string | null;
  completeAuthentication: (hints?: {
    isRestricted?: boolean;
    roles?: string[];
  }) => Promise<void>;
  refreshProfile: () => Promise<void>;
  switchCapability: (next: MobileCapability) => Promise<void>;
  markSessionExpired: () => Promise<void>;
  signOut: () => Promise<void>;
  signOutAll: () => Promise<void>;
  handleApiError: (err: unknown) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export interface AuthProviderProps {
  authService?: MobileAuthService;
  secureStorage?: SecureSessionStorage;
  children: React.ReactNode;
}

export function AuthProvider({
  authService: providedService,
  secureStorage,
  children,
}: AuthProviderProps) {
  const authService = useMemo(
    () =>
      providedService ??
      new MobileAuthService({
        secureStorage: secureStorage ?? new ExpoSecureSessionStorage(),
      }),
    [providedService, secureStorage]
  );

  const [phase, setPhase] = useState<AuthPhase>('bootstrapping');
  const [user, setUser] = useState<ResolvedUserCapabilities | null>(null);
  const [activeCapability, setActiveCapability] = useState<MobileCapability | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [lastError, setLastError] = useState<string | null>(null);

  const hydrate = useCallback(
    async (hints?: { isRestricted?: boolean; roles?: string[] }) => {
      setRefreshing(true);
      setLastError(null);
      try {
        const resolved = await authService.hydrateSession(hints);
        if (!resolved) {
          setUser(null);
          setActiveCapability(null);
          setPhase('unauthenticated');
          return;
        }
        const preferred = await authService.getStoredPreferredCapability();
        const chosen = selectAuthorizedCapability(resolved, preferred);
        setUser(resolved);
        setActiveCapability(chosen);
        setPhase('authenticated');
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          setUser(null);
          setActiveCapability(null);
          setPhase('session_expired');
          return;
        }
        const msg = err instanceof Error ? err.message : 'Unable to verify session.';
        setLastError(msg);
        // If we had no hydrated user yet, return to unauthenticated with error preserved
        setPhase((prev) => (prev === 'authenticated' ? 'authenticated' : 'unauthenticated'));
      } finally {
        setRefreshing(false);
      }
    },
    [authService]
  );

  useEffect(() => {
    void hydrate();
  }, [hydrate]);

  const completeAuthentication = useCallback(
    async (hints?: { isRestricted?: boolean; roles?: string[] }) => {
      await hydrate(hints);
    },
    [hydrate]
  );

  const refreshProfile = useCallback(async () => {
    await hydrate();
  }, [hydrate]);

  const switchCapability = useCallback(
    async (next: MobileCapability) => {
      if (!user) return;
      if (!user.availableCapabilities.includes(next)) {
        return;
      }
      setActiveCapability(next);
      await authService.setStoredPreferredCapability(user.userId, next);
    },
    [authService, user]
  );

  const markSessionExpired = useCallback(async () => {
    await authService.clearLocalSession();
    setUser(null);
    setActiveCapability(null);
    setPhase('session_expired');
  }, [authService]);

  const signOut = useCallback(async () => {
    await authService.logout();
    setUser(null);
    setActiveCapability(null);
    setPhase('unauthenticated');
  }, [authService]);

  const signOutAll = useCallback(async () => {
    await authService.logoutAll();
    setUser(null);
    setActiveCapability(null);
    setPhase('unauthenticated');
  }, [authService]);

  const handleApiError = useCallback(
    (err: unknown): boolean => {
      if (err instanceof UnauthorizedError) {
        void markSessionExpired();
        return true;
      }
      return false;
    },
    [markSessionExpired]
  );

  return (
    <AuthContext.Provider
      value={{
        phase,
        authService,
        user,
        activeCapability,
        refreshing,
        lastError,
        completeAuthentication,
        refreshProfile,
        switchCapability,
        markSessionExpired,
        signOut,
        signOutAll,
        handleApiError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside an AuthProvider.');
  }
  return ctx;
}
