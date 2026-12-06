'use client';

import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  getSafeUserErrorMessage,
  type OfficerContextResponse,
  type OfficerOverviewCounts,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

export interface OfficerWorkspaceContextValue {
  context: OfficerContextResponse | null;
  counts: OfficerOverviewCounts | null;
  selectedBranchId: string;
  setSelectedBranchId: (branchId: string) => void;
  isLoading: boolean;
  error: string | null;
  refreshContext: () => Promise<void>;
  refreshCounts: () => Promise<void>;
}

export const OfficerWorkspaceContext = createContext<OfficerWorkspaceContextValue | null>(null);

export function OfficerWorkspaceProvider({ children }: { children: React.ReactNode }) {
  const existing = useContext(OfficerWorkspaceContext);
  if (existing) {
    return <>{children}</>;
  }
  return <OfficerWorkspaceProviderInner>{children}</OfficerWorkspaceProviderInner>;
}

function OfficerWorkspaceProviderInner({ children }: { children: React.ReactNode }) {
  const [context, setContext] = useState<OfficerContextResponse | null>(null);
  const [counts, setCounts] = useState<OfficerOverviewCounts | null>(null);
  const [selectedBranchId, setSelectedBranchId] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadCounts = useCallback(async (branchId: string, canAccessWorkspace: boolean) => {
    if (!canAccessWorkspace || typeof apiClient.needsOfficer?.getOverview !== 'function') {
      return;
    }
    try {
      const overview = await apiClient.needsOfficer.getOverview(
        branchId ? { branch_id: branchId } : undefined
      );
      setCounts(overview.counts);
    } catch {
      // Keep counts non-blocking; individual screens surface full errors
    }
  }, []);

  const refreshContext = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const ctx = await apiClient.needsOfficer.getContext();
      setContext(ctx);
      if (!ctx.is_org_wide_scope && ctx.accessible_branches.length === 1) {
        const singleBranchId = ctx.accessible_branches[0].id;
        setSelectedBranchId(singleBranchId);
        await loadCounts(singleBranchId, ctx.can_access_workspace);
      } else {
        await loadCounts(selectedBranchId, ctx.can_access_workspace);
      }
    } catch (err) {
      setContext(null);
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to verify your Needs Officer workspace permissions.'
        )
      );
    } finally {
      setIsLoading(false);
    }
  }, [loadCounts, selectedBranchId]);

  const refreshCounts = useCallback(async () => {
    if (!context) return;
    await loadCounts(selectedBranchId, context.can_access_workspace);
  }, [context, loadCounts, selectedBranchId]);

  useEffect(() => {
    refreshContext();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (context?.can_access_workspace) {
      loadCounts(selectedBranchId, true);
    }
  }, [selectedBranchId, context?.can_access_workspace, loadCounts]);

  const value = useMemo<OfficerWorkspaceContextValue>(
    () => ({
      context,
      counts,
      selectedBranchId,
      setSelectedBranchId,
      isLoading,
      error,
      refreshContext,
      refreshCounts,
    }),
    [context, counts, selectedBranchId, isLoading, error, refreshContext, refreshCounts]
  );

  return (
    <OfficerWorkspaceContext.Provider value={value}>
      {children}
    </OfficerWorkspaceContext.Provider>
  );
}

export function useOfficerWorkspace(): OfficerWorkspaceContextValue {
  const ctx = useContext(OfficerWorkspaceContext);
  if (!ctx) {
    throw new Error('useOfficerWorkspace must be used within OfficerWorkspaceProvider');
  }
  return ctx;
}

export function useOptionalOfficerWorkspace(): OfficerWorkspaceContextValue | null {
  return useContext(OfficerWorkspaceContext);
}
