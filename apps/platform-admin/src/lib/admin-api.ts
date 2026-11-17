'use client';

import {
  ApiClient,
  ApiError,
  ForbiddenError,
  NotFoundError,
  UnauthorizedError,
  ValidationError,
  ConflictError,
} from '@unitecare/api-client';
import type {
  EntityLifecycleStanding,
  ClosureReadinessReport,
  PlatformAdminOverview,
  PlaceStandbyParams,
  RequestStandbyExtensionParams,
  ReviewStandbyExtensionParams,
  SubmitReactivationParams,
  ReviewReactivationParams,
  RequestClosureParams,
  ReactivationRequestRecord,
  LifecycleAuditEvent,
  StandbyDetails,
} from '@unitecare/api-client';

/**
 * Minimal typed fetch wrapper for lifecycle API calls.
 * Uses the same error-mapping semantics as the base ApiClient.
 */
async function lifecycleFetch<T>(
  baseUrl: string,
  path: string,
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = 'GET',
  body?: unknown,
  params?: Record<string, string | number | boolean | undefined | null>
): Promise<T> {
  let url = `${baseUrl}${path.startsWith('/') ? path : `/${path}`}`;

  if (params) {
    const searchParams = new URLSearchParams();
    for (const [key, val] of Object.entries(params)) {
      if (val !== undefined && val !== null) {
        searchParams.append(key, String(val));
      }
    }
    const qs = searchParams.toString();
    if (qs) {
      url += (url.includes('?') ? '&' : '?') + qs;
    }
  }

  const headers: Record<string, string> = {
    Accept: 'application/json',
  };

  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }

  // Propagate CSRF token if present
  if (typeof document !== 'undefined') {
    const match =
      document.cookie.match(/(?:^|;\s*)uc_csrf_token=([^;]*)/) ||
      document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/) ||
      document.cookie.match(/(?:^|;\s*)csrf_token=([^;]*)/);
    if (match && match[1]) {
      const tokenVal = decodeURIComponent(match[1]);
      headers['X-CSRF-Token'] = tokenVal;
      headers['X-CSRFToken'] = tokenVal;
    }
  }

  const response = await fetch(url, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    credentials: 'include',
  });

  if (!response.ok) {
    let detail = '';
    let raw: unknown = null;
    try {
      raw = await response.json();
      if (typeof raw === 'object' && raw !== null && 'detail' in raw) {
        detail = typeof (raw as Record<string, unknown>).detail === 'string'
          ? String((raw as Record<string, unknown>).detail)
          : JSON.stringify((raw as Record<string, unknown>).detail);
      }
    } catch {
      detail = await response.text().catch(() => '');
    }

    const msg = detail || `Request failed with HTTP status ${response.status}`;

    switch (response.status) {
      case 401:
        throw new UnauthorizedError(msg, detail, raw);
      case 403:
        throw new ForbiddenError(msg, detail, raw);
      case 404:
        throw new NotFoundError(msg, detail, raw);
      case 409:
        throw new ConflictError(msg, detail, raw);
      case 422:
        throw new ValidationError(
          msg,
          detail,
          Array.isArray((raw as { detail?: unknown })?.detail)
            ? (raw as { detail: { msg: string; type: string }[] }).detail
            : undefined,
          raw
        );
      default:
        throw new ApiError(response.status, msg, detail, raw);
    }
  }

  if (response.status === 204) {
    return {} as T;
  }

  return (await response.json()) as T;
}

/**
 * Lifecycle namespace for the Platform Admin application.
 * All endpoints require PLATFORM_ADMIN role; the backend enforces
 * authorization independently of this client.
 */
class LifecycleAdminApi {
  private readonly baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private fetch<T>(
    path: string,
    method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = 'GET',
    body?: unknown,
    params?: Record<string, string | number | boolean | undefined | null>
  ): Promise<T> {
    return lifecycleFetch<T>(this.baseUrl, path, method, body, params);
  }

  // -------------------------------------------------------------------------
  // Platform Admin Overview
  // -------------------------------------------------------------------------

  getAdminOverview(): Promise<PlatformAdminOverview> {
    return this.fetch<PlatformAdminOverview>('/api/v1/lifecycle/admin/overview');
  }

  triggerScheduler(): Promise<{ triggered: boolean; message: string }> {
    return this.fetch<{ triggered: boolean; message: string }>(
      '/api/v1/lifecycle/admin/scheduler/run',
      'POST'
    );
  }

  // -------------------------------------------------------------------------
  // Organization Lifecycle
  // -------------------------------------------------------------------------

  getOrganizationLifecycle(organizationId: string): Promise<EntityLifecycleStanding> {
    return this.fetch<EntityLifecycleStanding>(
      `/api/v1/lifecycle/organizations/${organizationId}`
    );
  }

  placeOrganizationStandby(
    organizationId: string,
    params: PlaceStandbyParams
  ): Promise<StandbyDetails> {
    return this.fetch<StandbyDetails>(
      `/api/v1/lifecycle/organizations/${organizationId}/standby`,
      'POST',
      params
    );
  }

  resumeOrganizationStandby(organizationId: string): Promise<unknown> {
    return this.fetch<unknown>(
      `/api/v1/lifecycle/organizations/${organizationId}/standby/resume`,
      'POST'
    );
  }

  // -------------------------------------------------------------------------
  // Branch Lifecycle
  // -------------------------------------------------------------------------

  getBranchLifecycle(branchId: string): Promise<EntityLifecycleStanding> {
    return this.fetch<EntityLifecycleStanding>(`/api/v1/lifecycle/branches/${branchId}`);
  }

  placeBranchStandby(branchId: string, params: PlaceStandbyParams): Promise<StandbyDetails> {
    return this.fetch<StandbyDetails>(
      `/api/v1/lifecycle/branches/${branchId}/standby`,
      'POST',
      params
    );
  }

  resumeBranchStandby(branchId: string): Promise<unknown> {
    return this.fetch<unknown>(
      `/api/v1/lifecycle/branches/${branchId}/standby/resume`,
      'POST'
    );
  }

  getBranchClosureReadiness(branchId: string): Promise<ClosureReadinessReport> {
    return this.fetch<ClosureReadinessReport>(
      `/api/v1/lifecycle/branches/${branchId}/closure-readiness`
    );
  }

  requestBranchClosure(branchId: string, params: RequestClosureParams): Promise<unknown> {
    return this.fetch<unknown>(
      `/api/v1/lifecycle/branches/${branchId}/closure-request`,
      'POST',
      params
    );
  }

  completeBranchClosure(branchId: string): Promise<unknown> {
    return this.fetch<unknown>(
      `/api/v1/lifecycle/branches/${branchId}/closure-complete`,
      'POST'
    );
  }

  cancelBranchClosure(branchId: string): Promise<unknown> {
    return this.fetch<unknown>(
      `/api/v1/lifecycle/branches/${branchId}/closure-cancel`,
      'POST'
    );
  }

  // -------------------------------------------------------------------------
  // Standby Extensions
  // -------------------------------------------------------------------------

  requestStandbyExtension(
    entityId: string,
    params: RequestStandbyExtensionParams
  ): Promise<StandbyDetails> {
    return this.fetch<StandbyDetails>(
      `/api/v1/lifecycle/standby/${entityId}/extension`,
      'POST',
      params
    );
  }

  reviewStandbyExtension(
    entityId: string,
    params: ReviewStandbyExtensionParams
  ): Promise<StandbyDetails> {
    return this.fetch<StandbyDetails>(
      `/api/v1/lifecycle/standby/${entityId}/review-extension`,
      'POST',
      params
    );
  }

  // -------------------------------------------------------------------------
  // Reactivation
  // -------------------------------------------------------------------------

  listPendingReactivations(): Promise<ReactivationRequestRecord[]> {
    return this.fetch<ReactivationRequestRecord[]>('/api/v1/lifecycle/reactivations');
  }

  submitReactivation(params: SubmitReactivationParams): Promise<ReactivationRequestRecord> {
    return this.fetch<ReactivationRequestRecord>(
      '/api/v1/lifecycle/reactivations',
      'POST',
      params
    );
  }

  completeReverification(requestId: string): Promise<ReactivationRequestRecord> {
    return this.fetch<ReactivationRequestRecord>(
      `/api/v1/lifecycle/reactivations/${requestId}/reverify`,
      'POST'
    );
  }

  reviewReactivation(
    requestId: string,
    params: ReviewReactivationParams
  ): Promise<ReactivationRequestRecord> {
    return this.fetch<ReactivationRequestRecord>(
      `/api/v1/lifecycle/reactivations/${requestId}/review`,
      'POST',
      params
    );
  }

  // -------------------------------------------------------------------------
  // History / Audit
  // -------------------------------------------------------------------------

  getLifecycleHistory(entityId: string, limit?: number): Promise<LifecycleAuditEvent[]> {
    return this.fetch<LifecycleAuditEvent[]>(
      `/api/v1/lifecycle/history/${entityId}`,
      'GET',
      undefined,
      limit !== undefined ? { limit } : undefined
    );
  }
}

/**
 * Composite admin API client combining the base ApiClient (auth, orgs,
 * branches) with the extended lifecycle admin namespace.
 */
class AdminApiClient {
  private readonly _base: ApiClient;
  public readonly lifecycle: LifecycleAdminApi;

  public readonly auth: ApiClient['auth'];
  public readonly organizations: ApiClient['organizations'];
  public readonly branches: ApiClient['branches'];

  constructor(baseUrl: string) {
    this._base = new ApiClient({ baseUrl });
    this.lifecycle = new LifecycleAdminApi(baseUrl);
    this.auth = this._base.auth;
    this.organizations = this._base.organizations;
    this.branches = this._base.branches;
  }
}

const resolvedBaseUrl =
  typeof window !== 'undefined' ? '' : process.env.BACKEND_API_URL || 'http://localhost:8000';

/**
 * Singleton admin API client instance for Platform Admin browser usage.
 */
export const adminApiClient = new AdminApiClient(resolvedBaseUrl);
