/**
 * UniteCare Central HTTP Client with automatic CSRF token propagation and typed error mapping.
 */

import {
  ApiError,
  ConflictError,
  ForbiddenError,
  NotFoundError,
  UnauthorizedError,
  ValidationError,
} from './errors.js';
import type {
  Branch,
  BranchCapabilities,
  BranchCreateInput,
  BranchListResponse,
  BranchOperationalStatus,
  BranchStatusUpdateInput,
  BranchUpdateInput,
  Organization,
  OrganizationCapabilities,
  OrganizationCategory,
  OrganizationListResponse,
  OrganizationStatus,
  OrganizationSummary,
  OrganizationUpdateInput,
  SessionMetadata,
} from './types.js';

export interface ApiClientOptions {
  baseUrl?: string;
  getAuthToken?: () => string | null | Promise<string | null>;
  getCsrfToken?: () => string | null | Promise<string | null>;
  fetchFn?: typeof fetch;
}

export class ApiClient {
  private readonly baseUrl: string;
  private readonly getAuthToken?: () => string | null | Promise<string | null>;
  private readonly getCsrfToken?: () => string | null | Promise<string | null>;
  private readonly fetch: typeof fetch;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? 'http://localhost:8000').replace(/\/+$/, '');
    this.getAuthToken = options.getAuthToken;
    this.getCsrfToken = options.getCsrfToken;
    this.fetch = options.fetchFn ?? globalThis.fetch.bind(globalThis);
  }

  private async request<T>(
    path: string,
    method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = 'GET',
    body?: unknown,
    params?: Record<string, string | number | boolean | undefined | null>
  ): Promise<T> {
    let url = `${this.baseUrl}${path.startsWith('/') ? path : `/${path}`}`;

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

    if (this.getAuthToken) {
      const token = await this.getAuthToken();
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }

    // Attach CSRF token on mutating requests if available
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
      if (this.getCsrfToken) {
        const csrfToken = await this.getCsrfToken();
        if (csrfToken) {
          headers['X-CSRF-Token'] = csrfToken;
        }
      } else if (typeof document !== 'undefined') {
        // Read uc_csrf_token cookie in browser context if present
        const match = document.cookie.match(/(?:^|; )uc_csrf_token=([^;]*)/);
        if (match && match[1]) {
          headers['X-CSRF-Token'] = decodeURIComponent(match[1]);
        }
      }
    }

    const response = await this.fetch(url, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: 'include', // Ensures browser sends uc_session HttpOnly cookie
    });

    if (!response.ok) {
      let detail = '';
      let raw: unknown = null;
      try {
        raw = await response.json();
        if (typeof raw === 'object' && raw !== null && 'detail' in raw) {
          detail = typeof raw.detail === 'string' ? raw.detail : JSON.stringify(raw.detail);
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
          throw new ValidationError(msg, detail, Array.isArray((raw as any)?.detail) ? (raw as any).detail : undefined, raw);
        default:
          throw new ApiError(response.status, msg, detail, raw);
      }
    }

    if (response.status === 204) {
      return {} as T;
    }

    return (await response.json()) as T;
  }

  // ============================================================================
  // Organizations API
  // ============================================================================

  public readonly organizations = {
    getMe: async (): Promise<Organization> => {
      return this.request<Organization>('/api/v1/organizations/me');
    },

    get: async (organizationId: string): Promise<Organization> => {
      return this.request<Organization>(`/api/v1/organizations/${organizationId}`);
    },

    update: async (organizationId: string, input: OrganizationUpdateInput): Promise<Organization> => {
      return this.request<Organization>(`/api/v1/organizations/${organizationId}`, 'PATCH', input);
    },

    getSummary: async (organizationId: string): Promise<OrganizationSummary> => {
      return this.request<OrganizationSummary>(`/api/v1/organizations/${organizationId}/summary`);
    },

    getCapabilities: async (organizationId: string): Promise<OrganizationCapabilities> => {
      return this.request<OrganizationCapabilities>(`/api/v1/organizations/${organizationId}/capabilities`);
    },

    getBranches: async (
      organizationId: string,
      query?: {
        skip?: number;
        limit?: number;
        operational_status?: BranchOperationalStatus;
        search?: string;
      }
    ): Promise<BranchListResponse> => {
      return this.request<BranchListResponse>(
        `/api/v1/organizations/${organizationId}/branches`,
        'GET',
        undefined,
        query
      );
    },

    createBranch: async (organizationId: string, input: BranchCreateInput): Promise<Branch> => {
      return this.request<Branch>(`/api/v1/organizations/${organizationId}/branches`, 'POST', input);
    },

    list: async (query?: {
      skip?: number;
      limit?: number;
      status?: OrganizationStatus;
      category?: OrganizationCategory;
      search?: string;
    }): Promise<OrganizationListResponse> => {
      return this.request<OrganizationListResponse>('/api/v1/organizations', 'GET', undefined, query);
    },
  };

  // ============================================================================
  // Branches API
  // ============================================================================

  public readonly branches = {
    list: async (query?: {
      skip?: number;
      limit?: number;
      operational_status?: BranchOperationalStatus;
      organization_id?: string;
      search?: string;
    }): Promise<BranchListResponse> => {
      return this.request<BranchListResponse>('/api/v1/branches', 'GET', undefined, query);
    },

    get: async (branchId: string): Promise<Branch> => {
      return this.request<Branch>(`/api/v1/branches/${branchId}`);
    },

    getCapabilities: async (branchId: string): Promise<BranchCapabilities> => {
      return this.request<BranchCapabilities>(`/api/v1/branches/${branchId}/capabilities`);
    },

    update: async (branchId: string, input: BranchUpdateInput): Promise<Branch> => {
      return this.request<Branch>(`/api/v1/branches/${branchId}`, 'PATCH', input);
    },

    updateStatus: async (
      branchId: string,
      operational_status: BranchOperationalStatus
    ): Promise<Branch> => {
      return this.request<Branch>(`/api/v1/branches/${branchId}/status`, 'PATCH', {
        operational_status,
      } as BranchStatusUpdateInput);
    },
  };

  // ============================================================================
  // Auth & Session API
  // ============================================================================

  public readonly auth = {
    getSession: async (): Promise<SessionMetadata> => {
      return this.request<SessionMetadata>('/api/v1/auth/session');
    },

    logout: async (): Promise<{ status: string; message: string }> => {
      return this.request<{ status: string; message: string }>('/api/v1/auth/logout', 'POST');
    },
  };
}
