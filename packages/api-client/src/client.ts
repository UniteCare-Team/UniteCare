/**
 * UniteCare API Client Implementation
 * Strongly typed HTTP client with error unwrapping and cookie-session support.
 */

import type {
  AcceptInvitationResponse,
  AdministratorDTO,
  AppointOwnerRequest,
  GovernancePolicyDTO,
  InitiateTransferRequest,
  InvitationDetailsResponse,
  InvitationDTO,
  InviteAdministratorRequest,
  IssueInvitationResponse,
  OrganizationOwnerDTO,
  OwnershipTransferDTO,
  RemoveOwnerRequest,
  ResendInvitationRequest,
  ResendInvitationResponse,
  ReviewTransferRequest,
  RevokeInvitationRequest,
  SetPrimaryRepresentativeRequest,
  SetupInvitedPasswordRequest,
  SetupInvitedPasswordResponse,
  UpdatePolicyRequest,
} from './types';

export interface ApiClientConfig {
  baseUrl: string;
  fetchFn?: typeof fetch;
  getAuthToken?: () => string | null;
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    public readonly rawError?: unknown,
  ) {
    super(`API Error ${status}: ${detail}`);
    this.name = 'ApiError';
  }
}

export class UniteCareApiClient {
  private readonly baseUrl: string;
  private readonly fetchFn: typeof fetch;
  private readonly getAuthToken?: () => string | null;

  constructor(config: ApiClientConfig) {
    this.baseUrl = config.baseUrl.replace(/\/+$/, '');
    this.fetchFn = config.fetchFn || globalThis.fetch.bind(globalThis);
    this.getAuthToken = config.getAuthToken;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {},
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;
    const headers = new Headers(options.headers);

    if (!headers.has('Content-Type') && options.body && typeof options.body === 'string') {
      headers.set('Content-Type', 'application/json');
    }
    if (!headers.has('Accept')) {
      headers.set('Accept', 'application/json');
    }

    if (this.getAuthToken) {
      const token = this.getAuthToken();
      if (token && !headers.has('Authorization')) {
        headers.set('Authorization', `Bearer ${token}`);
      }
    }

    const response = await this.fetchFn(url, {
      ...options,
      headers,
      credentials: options.credentials || 'include',
    });

    if (!response.ok) {
      let detail = `Request failed with status ${response.status}`;
      try {
        const errorJson = await response.json();
        detail = errorJson.detail || errorJson.message || JSON.stringify(errorJson);
      } catch {
        const text = await response.text();
        if (text) detail = text;
      }
      throw new ApiError(response.status, detail);
    }

    if (response.status === 204) {
      return undefined as unknown as T;
    }

    return response.json() as Promise<T>;
  }

  // ============================================================================
  // Governance & Administrator Management
  // ============================================================================

  readonly governance = {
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
  // Public Invitation Acceptance & Password Setup
  // ============================================================================

  readonly invitations = {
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

  readonly mobileAuth = {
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

