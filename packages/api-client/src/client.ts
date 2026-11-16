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
} from './errors';
import type {
  AcceptInvitationRequest,
  AcceptInvitationResponse,
  AdministratorDTO,
  AppointOwnerRequest,
  Branch,
  BranchCapabilities,
  BranchCreateInput,
  BranchListResponse,
  BranchOperationalStatus,
  BranchStatusUpdateInput,
  BranchUpdateInput,
  GovernancePolicyDTO,
  InitiateTransferRequest,
  InvitationDetailsResponse,
  InvitationDTO,
  InviteAdministratorRequest,
  IssueInvitationResponse,
  Organization,
  OrganizationCapabilities,
  OrganizationCategory,
  OrganizationListResponse,
  OrganizationOwnerDTO,
  OrganizationStatus,
  OrganizationSummary,
  OrganizationUpdateInput,
  OwnershipTransferDTO,
  RemoveOwnerRequest,
  ResendInvitationRequest,
  ResendInvitationResponse,
  ReviewTransferRequest,
  RevokeInvitationRequest,
  SessionMetadata,
  SetPrimaryRepresentativeRequest,
  SetupInvitedPasswordRequest,
  SetupInvitedPasswordResponse,
  UpdatePolicyRequest,
} from './types';

export { ApiError, ConflictError, ForbiddenError, NotFoundError, UnauthorizedError, ValidationError };

export interface ApiClientOptions {
  baseUrl?: string;
  getAuthToken?: () => string | null | Promise<string | null>;
  getCsrfToken?: () => string | null | Promise<string | null>;
  fetchFn?: typeof fetch;
}

export type ApiClientConfig = ApiClientOptions;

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
    methodOrOptions: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' | RequestInit = 'GET',
    body?: unknown,
    params?: Record<string, string | number | boolean | undefined | null>
  ): Promise<T> {
    let method = 'GET';
    let requestBody: unknown = undefined;
    let customHeaders: HeadersInit | undefined = undefined;

    if (typeof methodOrOptions === 'object' && methodOrOptions !== null) {
      method = methodOrOptions.method || 'GET';
      requestBody = methodOrOptions.body;
      customHeaders = methodOrOptions.headers;
    } else {
      method = methodOrOptions;
      requestBody = body !== undefined ? JSON.stringify(body) : undefined;
    }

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

    if (requestBody !== undefined && typeof requestBody === 'string') {
      headers['Content-Type'] = 'application/json';
    }

    if (customHeaders) {
      if (customHeaders instanceof Headers) {
        customHeaders.forEach((val, key) => {
          headers[key] = val;
        });
      } else if (Array.isArray(customHeaders)) {
        for (const [key, val] of customHeaders) {
          headers[key] = val;
        }
      } else {
        Object.assign(headers, customHeaders);
      }
    }

    if (this.getAuthToken) {
      const token = await this.getAuthToken();
      if (token && !headers['Authorization']) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }

    // Attach CSRF token on mutating requests if available
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method.toUpperCase())) {
      if (this.getCsrfToken) {
        const csrfToken = await this.getCsrfToken();
        if (csrfToken && !headers['X-CSRF-Token']) {
          headers['X-CSRF-Token'] = csrfToken;
        }
      } else if (typeof document !== 'undefined') {
        const match = document.cookie.match(/(?:^|; )uc_csrf_token=([^;]*)/);
        if (match && match[1] && !headers['X-CSRF-Token']) {
          headers['X-CSRF-Token'] = decodeURIComponent(match[1]);
        }
      }
    }

    const response = await this.fetch(url, {
      method,
      headers,
      body: requestBody as BodyInit | null | undefined,
      credentials: 'include',
    });

    if (!response.ok) {
      let detail = `Request failed with HTTP status ${response.status}`;
      let raw: unknown = null;
      try {
        raw = await response.json();
        if (typeof raw === 'object' && raw !== null) {
          const rawObj = raw as Record<string, unknown>;
          if (rawObj.detail) {
            detail = typeof rawObj.detail === 'string' ? rawObj.detail : JSON.stringify(rawObj.detail);
          } else if (rawObj.message) {
            detail = typeof rawObj.message === 'string' ? rawObj.message : JSON.stringify(rawObj.message);
          }
        }
      } catch {
        const text = await response.text().catch(() => '');
        if (text) {
          detail = text;
        }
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
            Array.isArray((raw as any)?.detail) ? (raw as any).detail : undefined,
            raw
          );
        default:
          throw new ApiError(response.status, msg, detail, raw);
      }
    }

    if (response.status === 204) {
      return undefined as unknown as T;
    }

    return (await response.json()) as T;
  }

  // ============================================================================
  // Organizations API (WP6-A)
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
  // Branches API (WP6-A)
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
  // Auth & Session API (WP6-A)
  // ============================================================================

  public readonly auth = {
    getSession: async (): Promise<SessionMetadata> => {
      return this.request<SessionMetadata>('/api/v1/auth/session');
    },

    logout: async (): Promise<{ status: string; message: string }> => {
      return this.request<{ status: string; message: string }>('/api/v1/auth/logout', 'POST');
    },
  };

  // ============================================================================
  // Governance & Administrator Management (WP6-C)
  // ============================================================================

  public readonly governance = {
    listAdministrators: (
      organizationId: string,
      status?: string,
      scopeType?: string,
    ): Promise<AdministratorDTO[]> => {
      const params = new URLSearchParams();
      if (status) params.append('status', status);
      if (scopeType) params.append('scope_type', scopeType);
      const query = params.toString() ? `?${params.toString()}` : '';
      return this.request<AdministratorDTO[]>(
        `/api/v1/organizations/${organizationId}/administrators${query}`,
      );
    },

    revokeAdministrator: (
      organizationId: string,
      userId: string,
      roleCode: string,
      scopeType: string,
      scopeId: string,
    ): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>(
        `/api/v1/organizations/${organizationId}/administrators/${userId}/revoke`,
        {
          method: 'POST',
          body: JSON.stringify({
            role_code: roleCode,
            scope_type: scopeType,
            scope_id: scopeId,
          }),
        },
      );
    },

    issueInvitation: (
      organizationId: string,
      payload: InviteAdministratorRequest,
    ): Promise<IssueInvitationResponse> => {
      return this.request<IssueInvitationResponse>(
        `/api/v1/organizations/${organizationId}/invitations`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },

    listInvitations: (
      organizationId: string,
      status?: string,
    ): Promise<InvitationDTO[]> => {
      const query = status ? `?status=${encodeURIComponent(status)}` : '';
      return this.request<InvitationDTO[]>(
        `/api/v1/organizations/${organizationId}/invitations${query}`,
      );
    },

    getInvitation: (
      organizationId: string,
      invitationId: string,
    ): Promise<InvitationDTO> => {
      return this.request<InvitationDTO>(
        `/api/v1/organizations/${organizationId}/invitations/${invitationId}`,
      );
    },

    resendInvitation: (
      organizationId: string,
      invitationId: string,
      payload?: ResendInvitationRequest,
    ): Promise<ResendInvitationResponse> => {
      return this.request<ResendInvitationResponse>(
        `/api/v1/organizations/${organizationId}/invitations/${invitationId}/resend`,
        {
          method: 'POST',
          body: JSON.stringify(payload || {}),
        },
      );
    },

    revokeInvitation: (
      organizationId: string,
      invitationId: string,
      payload?: RevokeInvitationRequest,
    ): Promise<InvitationDTO> => {
      return this.request<InvitationDTO>(
        `/api/v1/organizations/${organizationId}/invitations/${invitationId}/revoke`,
        {
          method: 'POST',
          body: JSON.stringify(payload || {}),
        },
      );
    },

    // Ownership
    listOwners: (organizationId: string): Promise<OrganizationOwnerDTO[]> => {
      return this.request<OrganizationOwnerDTO[]>(
        `/api/v1/organizations/${organizationId}/owners`,
      );
    },

    appointOwner: (
      organizationId: string,
      payload: AppointOwnerRequest,
    ): Promise<OrganizationOwnerDTO> => {
      return this.request<OrganizationOwnerDTO>(
        `/api/v1/organizations/${organizationId}/owners`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },

    removeOwner: (
      organizationId: string,
      payload: RemoveOwnerRequest,
    ): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>(
        `/api/v1/organizations/${organizationId}/owners/remove`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },

    setPrimaryRepresentative: (
      organizationId: string,
      payload: SetPrimaryRepresentativeRequest,
    ): Promise<OrganizationOwnerDTO> => {
      return this.request<OrganizationOwnerDTO>(
        `/api/v1/organizations/${organizationId}/owners/primary`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },

    // Governance Policy
    getPolicy: (organizationId: string): Promise<GovernancePolicyDTO> => {
      return this.request<GovernancePolicyDTO>(
        `/api/v1/organizations/${organizationId}/governance/policy`,
      );
    },

    updatePolicy: (
      organizationId: string,
      payload: UpdatePolicyRequest,
    ): Promise<GovernancePolicyDTO> => {
      return this.request<GovernancePolicyDTO>(
        `/api/v1/organizations/${organizationId}/governance/policy`,
        {
          method: 'PUT',
          body: JSON.stringify(payload),
        },
      );
    },

    // Ownership Transfer
    initiateTransfer: (
      organizationId: string,
      payload: InitiateTransferRequest,
    ): Promise<OwnershipTransferDTO> => {
      return this.request<OwnershipTransferDTO>(
        `/api/v1/organizations/${organizationId}/governance/transfers`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },

    listTransfers: (
      organizationId: string,
      status?: string,
    ): Promise<OwnershipTransferDTO[]> => {
      const query = status ? `?status=${encodeURIComponent(status)}` : '';
      return this.request<OwnershipTransferDTO[]>(
        `/api/v1/organizations/${organizationId}/governance/transfers${query}`,
      );
    },

    reviewTransfer: (
      organizationId: string,
      transferId: string,
      payload: ReviewTransferRequest,
    ): Promise<OwnershipTransferDTO> => {
      return this.request<OwnershipTransferDTO>(
        `/api/v1/organizations/${organizationId}/governance/transfers/${transferId}/review`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },

    platformReviewTransfer: (
      transferId: string,
      payload: ReviewTransferRequest,
    ): Promise<OwnershipTransferDTO> => {
      return this.request<OwnershipTransferDTO>(
        `/api/v1/platform/governance/transfers/${transferId}/review`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },
  };

  // ============================================================================
  // Public Invitation Acceptance & Password Setup (WP6-C)
  // ============================================================================

  public readonly invitations = {
    getDetails: (token: string): Promise<InvitationDetailsResponse> => {
      return this.request<InvitationDetailsResponse>(
        '/api/v1/invitations/details',
        {
          method: 'POST',
          body: JSON.stringify({ token }),
        },
      );
    },

    accept: (token: string): Promise<AcceptInvitationResponse> => {
      return this.request<AcceptInvitationResponse>(
        '/api/v1/invitations/accept',
        {
          method: 'POST',
          body: JSON.stringify({ token }),
        },
      );
    },

    setupPassword: (
      payload: SetupInvitedPasswordRequest,
    ): Promise<SetupInvitedPasswordResponse> => {
      return this.request<SetupInvitedPasswordResponse>(
        '/api/v1/auth/invitation/setup-password',
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
      );
    },
  };

  // ============================================================================
  // Mobile OTP Authentication (WP5-C foundation)
  // ============================================================================

  public readonly mobileAuth = {
    requestOtp: (phone: string): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>(
        '/api/v1/auth/otp/request',
        {
          method: 'POST',
          body: JSON.stringify({ phone_number: phone }),
        },
      );
    },

    verifyOtp: (
      phone: string,
      code: string,
    ): Promise<{ success: boolean; user_id: string; session_token?: string }> => {
      return this.request<{ success: boolean; user_id: string; session_token?: string }>(
        '/api/v1/auth/otp/verify',
        {
          method: 'POST',
          body: JSON.stringify({ phone_number: phone, code }),
        },
      );
    },
  };
}

export const UniteCareApiClient = ApiClient;
export type UniteCareApiClient = ApiClient;
