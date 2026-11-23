'use client';

import { ApiClient } from '@unitecare/api-client';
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
  StorageHealthResponse,
} from '@unitecare/api-client';

/**
 * Lifecycle namespace for the Platform Admin application.
 * Delegates through ApiClient so response Content-Type validation, HTML challenge
 * protection, timeouts, and safe error normalization stay consistent across portals.
 * All endpoints require PLATFORM_ADMIN role; the backend enforces
 * authorization independently of this client.
 */
class LifecycleAdminApi {
  private readonly _client: ApiClient;

  constructor(client: ApiClient) {
    this._client = client;
  }

  private fetch<T>(
    path: string,
    method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = 'GET',
    body?: unknown,
    params?: Record<string, string | number | boolean | undefined | null>
  ): Promise<T> {
    return this._client.request<T>(path, method, body, params);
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
    this.lifecycle = new LifecycleAdminApi(this._base);
    this.auth = this._base.auth;
    this.organizations = this._base.organizations;
    this.branches = this._base.branches;
  }

  public getAdminStorageHealth(): Promise<StorageHealthResponse> {
    return this._base.getAdminStorageHealth();
  }
}

const resolvedBaseUrl =
  typeof window !== 'undefined' ? '' : process.env.BACKEND_API_URL || 'http://localhost:8000';

/**
 * Singleton admin API client instance for Platform Admin browser usage.
 */
export const adminApiClient = new AdminApiClient(resolvedBaseUrl);
