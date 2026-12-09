/**
 * Offline Reports & Sync State Context
 *
 * Scopes local drafts and submission receipts strictly to the authenticated canonical userId.
 */

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import type {
  SubmissionIntakeExtractInput,
  SubmissionIntakeExtractResponse,
} from '@unitecare/api-client';
import {
  OfflineReportStore,
  type LocalFieldReportRecord,
  type ReportTrack,
  type SaveReportDraftInput,
  type SubmitReportOptions,
} from '../services/offlineReports';
import { ExpoAsyncKeyValueStorage, type KeyValueStorage } from '../storage/keyValueStorage';
import { useAuth } from './AuthContext';

export interface ReportsContextValue {
  reports: LocalFieldReportRecord[];
  loading: boolean;
  reload: () => Promise<void>;
  getByTrack: (track: ReportTrack) => LocalFieldReportRecord[];
  saveDraft: (input: SaveReportDraftInput) => Promise<LocalFieldReportRecord>;
  deleteDraft: (localId: string) => Promise<void>;
  submitReport: (
    localId: string,
    options: SubmitReportOptions
  ) => Promise<LocalFieldReportRecord>;
  refreshReport: (localId: string) => Promise<LocalFieldReportRecord | null>;
  refreshAllSubmitted: (track?: ReportTrack) => Promise<void>;
  respondClarification: (
    localId: string,
    payload: {
      response_notes: string;
      additional_notes?: string | null;
      affected_people_count?: number | null;
      affected_families_count?: number | null;
    }
  ) => Promise<LocalFieldReportRecord>;
  respondNeedInquiry: (
    localId: string,
    payload: {
      response_message: string;
      additional_context?: string | null;
    }
  ) => Promise<LocalFieldReportRecord>;
  extractIntake: (
    payload: SubmissionIntakeExtractInput
  ) => Promise<SubmissionIntakeExtractResponse>;
}

const ReportsContext = createContext<ReportsContextValue | null>(null);

export interface ReportsProviderProps {
  storage?: KeyValueStorage;
  children: React.ReactNode;
}

export function ReportsProvider({ storage, children }: ReportsProviderProps) {
  const { user, authService, handleApiError } = useAuth();
  const store = useMemo(
    () => new OfflineReportStore(storage ?? new ExpoAsyncKeyValueStorage()),
    [storage]
  );

  const [reports, setReports] = useState<LocalFieldReportRecord[]>([]);
  const [loading, setLoading] = useState(false);

  const userId = user?.userId ?? null;

  const reload = useCallback(async () => {
    if (!userId) {
      setReports([]);
      return;
    }
    setLoading(true);
    try {
      const items = await store.listReports(userId);
      setReports(items);
    } finally {
      setLoading(false);
    }
  }, [store, userId]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const getByTrack = useCallback(
    (track: ReportTrack) => reports.filter((r) => r.track === track),
    [reports]
  );

  const saveDraft = useCallback(
    async (input: SaveReportDraftInput): Promise<LocalFieldReportRecord> => {
      if (!userId) throw new Error('Sign in required to save drafts.');
      const saved = await store.saveDraft(userId, input);
      await reload();
      return saved;
    },
    [reload, store, userId]
  );

  const deleteDraft = useCallback(
    async (localId: string): Promise<void> => {
      if (!userId) return;
      await store.deleteDraft(userId, localId);
      await reload();
    },
    [reload, store, userId]
  );

  const submitReport = useCallback(
    async (
      localId: string,
      options: SubmitReportOptions
    ): Promise<LocalFieldReportRecord> => {
      if (!userId) throw new Error('Sign in required to submit reports.');
      try {
        const result = await store.submitReport(authService.api, userId, localId, options);
        await reload();
        return result;
      } catch (err) {
        await reload();
        handleApiError(err);
        throw err;
      }
    },
    [authService.api, handleApiError, reload, store, userId]
  );

  const refreshReport = useCallback(
    async (localId: string): Promise<LocalFieldReportRecord | null> => {
      if (!userId) return null;
      const target = reports.find((r) => r.localId === localId);
      if (!target || !target.backendRecordId) return target ?? null;

      try {
        const refreshed =
          target.track === 'volunteer_field_submission'
            ? await store.refreshSubmittedVolunteerReport(authService.api, userId, localId)
            : await store.refreshSubmittedIndependentNeed(authService.api, userId, localId);
        await reload();
        return refreshed;
      } catch (err) {
        handleApiError(err);
        throw err;
      }
    },
    [authService.api, handleApiError, reload, reports, store, userId]
  );

  const refreshAllSubmitted = useCallback(
    async (track?: ReportTrack) => {
      if (!userId) return;
      const targets = reports.filter(
        (r) =>
          r.syncState === 'submitted' &&
          Boolean(r.backendRecordId) &&
          (!track || r.track === track)
      );
      for (const item of targets) {
        try {
          if (item.track === 'volunteer_field_submission') {
            await store.refreshSubmittedVolunteerReport(
              authService.api,
              userId,
              item.localId
            );
          } else {
            await store.refreshSubmittedIndependentNeed(
              authService.api,
              userId,
              item.localId
            );
          }
        } catch (err) {
          if (handleApiError(err)) {
            return;
          }
        }
      }
      await reload();
    },
    [authService.api, handleApiError, reload, reports, store, userId]
  );

  const respondClarification = useCallback(
    async (
      localId: string,
      payload: {
        response_notes: string;
        additional_notes?: string | null;
        affected_people_count?: number | null;
        affected_families_count?: number | null;
      }
    ): Promise<LocalFieldReportRecord> => {
      if (!userId) throw new Error('Sign in required.');
      try {
        const updated = await store.respondToClarification(
          authService.api,
          userId,
          localId,
          payload
        );
        await reload();
        return updated;
      } catch (err) {
        handleApiError(err);
        throw err;
      }
    },
    [authService.api, handleApiError, reload, store, userId]
  );

  const respondNeedInquiry = useCallback(
    async (
      localId: string,
      payload: {
        response_message: string;
        additional_context?: string | null;
      }
    ): Promise<LocalFieldReportRecord> => {
      if (!userId) throw new Error('Sign in required.');
      try {
        const updated = await store.respondToNeedInquiry(
          authService.api,
          userId,
          localId,
          payload
        );
        await reload();
        return updated;
      } catch (err) {
        handleApiError(err);
        throw err;
      }
    },
    [authService.api, handleApiError, reload, store, userId]
  );

  const extractIntake = useCallback(
    async (
      payload: SubmissionIntakeExtractInput
    ): Promise<SubmissionIntakeExtractResponse> => {
      if (!userId) throw new Error('Sign in required to extract intake notes or documents.');
      try {
        return await authService.api.needsOfficer.extractIntake(payload);
      } catch (err) {
        handleApiError(err);
        throw err;
      }
    },
    [authService.api, handleApiError, userId]
  );

  return (
    <ReportsContext.Provider
      value={{
        reports,
        loading,
        reload,
        getByTrack,
        saveDraft,
        deleteDraft,
        submitReport,
        refreshReport,
        refreshAllSubmitted,
        respondClarification,
        respondNeedInquiry,
        extractIntake,
      }}
    >
      {children}
    </ReportsContext.Provider>
  );
}

export function useReports(): ReportsContextValue {
  const ctx = useContext(ReportsContext);
  if (!ctx) {
    throw new Error('useReports must be used inside a ReportsProvider.');
  }
  return ctx;
}
