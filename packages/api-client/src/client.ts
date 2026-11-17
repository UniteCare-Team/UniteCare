/**
 * UniteCare API Client
 * Consolidated client integrating WP6-A (Organizations & Branches),
 * WP6-B (NGO Onboarding & Verification), WP6-C (Governance & Invitations),
 * and WP5 Authentication.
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
  ApplicantEmailVerifyRequest,
  ApplicantEmailVerifyResponse,
  ApplicantRegistrationRequest,
  ApplicantRegistrationResponse,
  ApplicationDetail,
  ApplicationDraftCreateRequest,
  ApplicationDraftUpdateRequest,
  ApplicationRevision,
  AppointOwnerRequest,
  Branch,
  BranchCapabilities,
  BranchCreateInput,
  BranchListResponse,
  BranchOperationalStatus,
  BranchStatusUpdateInput,
  BranchUpdateInput,
  CorrectionRequestPayload,
  DocumentResponse,
  DocumentUploadRequest,
  GovernanceHistoryDTO,
  GovernancePolicyDTO,
  InitiateTransferRequest,
  InvitationDTO,
  InvitationDetailsResponse,
  InviteAdministratorRequest,
  IssueInvitationResponse,
  OnboardingApplicationSummary,
  Organization,
  OrganizationCapabilities,
  OrganizationCategory,
  OrganizationListResponse,
  OrganizationOwnerDTO,
  OrganizationStatus,
  OrganizationSummary,
  OrganizationUpdateInput,
  OwnershipTransferDTO,
  PaginatedApplications,
  PasswordLoginResponse,
  RemoveOwnerRequest,
  ResendInvitationRequest,
  ResendInvitationResponse,
  RevokeInvitationRequest,
  ReviewApproveRequest,
  ReviewRejectRequest,
  ReviewTransferRequest,
  SessionMetadata,
  SetPrimaryRepresentativeRequest,
  SetupInvitedPasswordRequest,
  SetupInvitedPasswordResponse,
  UpdatePolicyRequest,
} from './types';

export {
  ApiError,
  ConflictError,
  ForbiddenError,
  NotFoundError,
  UnauthorizedError,
  ValidationError,
};

export interface ApiClientOptions {
  baseUrl?: string;
  bearerToken?: string | null;
  getBearerToken?: () => string | null | Promise<string | null>;
  getAuthToken?: () => string | null | Promise<string | null>;
  getCsrfToken?: () => string | null | Promise<string | null>;
  fetchFn?: typeof fetch;
}

export type ApiClientConfig = ApiClientOptions;

export class ApiClient {
  private readonly baseUrl: string;
  private bearerToken: string | null = null;
  private readonly getAuthToken?: () => string | null | Promise<string | null>;
  private readonly getCsrfToken?: () => string | null | Promise<string | null>;
  private readonly fetch: typeof fetch;

  constructor(options: ApiClientOptions = {}) {
    const defaultBase = typeof window !== 'undefined' ? '' : 'http://localhost:8000';
    const rawBase =
      options.baseUrl !== undefined
        ? options.baseUrl
        : (typeof process !== 'undefined' && process.env?.NEXT_PUBLIC_API_URL) || defaultBase;
    this.baseUrl = rawBase.replace(/\/+$/, '');
    this.bearerToken = options.bearerToken ?? null;
    this.getAuthToken = options.getBearerToken ?? options.getAuthToken;
    this.getCsrfToken = options.getCsrfToken;
    this.fetch = options.fetchFn ?? globalThis.fetch.bind(globalThis);
  }

  public setBearerToken(token: string | null): void {
    this.bearerToken = token;
  }

  public async request<T>(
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

    const cleanBase = this.baseUrl.replace(/\/+$/, '');
    let cleanPath = path.startsWith('/') ? path : `/${path}`;

    if (cleanBase.endsWith('/api/v1') && cleanPath.startsWith('/api/v1/')) {
      cleanPath = cleanPath.substring(7);
    } else if (!cleanBase.endsWith('/api/v1') && !cleanPath.startsWith('/api/v1')) {
      cleanPath = `/api/v1${cleanPath}`;
    }

    let url = `${cleanBase}${cleanPath}`;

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

    if (this.bearerToken) {
      if (!headers['Authorization']) {
        headers['Authorization'] = `Bearer ${this.bearerToken}`;
      }
    } else if (this.getAuthToken) {
      const token = await this.getAuthToken();
      if (token && !headers['Authorization']) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }

    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method.toUpperCase())) {
      if (this.getCsrfToken) {
        const csrfToken = await this.getCsrfToken();
        if (csrfToken && !headers['X-CSRF-Token']) {
          headers['X-CSRF-Token'] = csrfToken;
        }
      } else if (typeof document !== 'undefined') {
        const match =
          document.cookie.match(/(?:^|;\s*)uc_csrf_token=([^;]*)/) ||
          document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/) ||
          document.cookie.match(/(?:^|;\s*)csrf_token=([^;]*)/);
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

    if (response.status === 204) {
      return undefined as unknown as T;
    }

    let detail = `Request failed with HTTP status ${response.status}`;
    let raw: unknown = null;

    try {
      const text = await response.text();
      if (text) {
        try {
          raw = JSON.parse(text);
        } catch {
          raw = text;
        }
      }
    } catch {
      raw = null;
    }

    if (typeof raw === 'object' && raw !== null) {
      const rawObj = raw as Record<string, unknown>;
      if (rawObj.detail) {
        detail = typeof rawObj.detail === 'string' ? rawObj.detail : JSON.stringify(rawObj.detail);
      } else if (rawObj.message) {
        detail = typeof rawObj.message === 'string' ? rawObj.message : JSON.stringify(rawObj.message);
      }
    } else if (typeof raw === 'string') {
      detail = raw;
    }

    if (!response.ok) {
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
        case 400:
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

    return (raw !== null ? raw : undefined) as T;
  }

  // ============================================================================
  // Organizations API (WP6-A)
  // ============================================================================

  public readonly organizations = {
    getMe: async (): Promise<Organization> => {
      return this.request<Organization>('/organizations/me');
    },

    get: async (organizationId: string): Promise<Organization> => {
      return this.request<Organization>(`/organizations/${organizationId}`);
    },

    update: async (organizationId: string, input: OrganizationUpdateInput): Promise<Organization> => {
      return this.request<Organization>(`/organizations/${organizationId}`, 'PATCH', input);
    },

    getSummary: async (organizationId: string): Promise<OrganizationSummary> => {
      return this.request<OrganizationSummary>(`/organizations/${organizationId}/summary`);
    },

    getCapabilities: async (organizationId: string): Promise<OrganizationCapabilities> => {
      return this.request<OrganizationCapabilities>(`/organizations/${organizationId}/capabilities`);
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
        `/organizations/${organizationId}/branches`,
        'GET',
        undefined,
        query
      );
    },

    createBranch: async (organizationId: string, input: BranchCreateInput): Promise<Branch> => {
      return this.request<Branch>(`/organizations/${organizationId}/branches`, 'POST', input);
    },

    list: async (query?: {
      skip?: number;
      limit?: number;
      status?: OrganizationStatus;
      category?: OrganizationCategory;
      search?: string;
    }): Promise<OrganizationListResponse> => {
      return this.request<OrganizationListResponse>('/organizations', 'GET', undefined, query);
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
      return this.request<BranchListResponse>('/branches', 'GET', undefined, query);
    },

    get: async (branchId: string): Promise<Branch> => {
      return this.request<Branch>(`/branches/${branchId}`);
    },

    getCapabilities: async (branchId: string): Promise<BranchCapabilities> => {
      return this.request<BranchCapabilities>(`/branches/${branchId}/capabilities`);
    },

    update: async (branchId: string, input: BranchUpdateInput): Promise<Branch> => {
      return this.request<Branch>(`/branches/${branchId}`, 'PATCH', input);
    },

    updateStatus: async (
      branchId: string,
      operational_status: BranchOperationalStatus
    ): Promise<Branch> => {
      return this.request<Branch>(`/branches/${branchId}/status`, 'PATCH', {
        operational_status,
      } as BranchStatusUpdateInput);
    },
  };

  // ============================================================================
  // Auth & Session API (WP6-A & WP5)
  // ============================================================================

  public readonly auth = {
    getSession: async (): Promise<SessionMetadata> => {
      return this.request<SessionMetadata>('/auth/session');
    },

    getCurrentSession: async (): Promise<SessionMetadata> => {
      return this.request<SessionMetadata>('/auth/session');
    },

    login: async (payload: {
      email?: string;
      identifier?: string;
      password?: string;
      client_type?: string;
      scope?: any;
    }): Promise<PasswordLoginResponse> => {
      return this.request<PasswordLoginResponse>('/auth/login', 'POST', payload);
    },

    logout: async (): Promise<{ status?: string; success?: boolean; message: string }> => {
      return this.request<{ status?: string; success?: boolean; message: string }>('/auth/logout', 'POST');
    },

    verifyMfa: async (payload: { challenge_token: string; code?: string; totp_code?: string }): Promise<any> => {
      return this.request<any>('/auth/mfa/login/verify', 'POST', {
        challenge_token: payload.challenge_token,
        totp_code: payload.code || payload.totp_code,
      });
    },

    verifyMfaRecovery: async (payload: { challenge_token: string; recovery_code?: string; code?: string }): Promise<any> => {
      return this.request<any>('/auth/mfa/recovery/verify', 'POST', {
        challenge_token: payload.challenge_token,
        recovery_code: payload.recovery_code || payload.code,
      });
    },

    requestPasswordReset: async (payload: { email: string }): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>('/auth/password-reset/request', 'POST', payload);
    },

    confirmPasswordReset: async (payload: { token: string; new_password: string }): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>('/auth/password-reset/confirm', 'POST', payload);
    },
  };

  // ============================================================================
  // Governance & Administrator Management (WP6-C)
  // ============================================================================

  public readonly governance = {
    listAdministrators: async (
      organizationId: string,
      status?: string,
      scopeType?: string
    ): Promise<AdministratorDTO[]> => {
      const params = new URLSearchParams();
      if (status) params.append('status', status);
      if (scopeType) params.append('scope_type', scopeType);
      const query = params.toString() ? `?${params.toString()}` : '';
      const raw = await this.request<any>(
        `/organizations/${organizationId}/administrators${query}`
      );
      if (Array.isArray(raw)) {
        return raw;
      }
      const items = Array.isArray(raw?.administrators) ? raw.administrators : [];
      return items.map((a: any) => ({
        grantId: a.grantId ?? `${a.user_id}-${a.role_code}-${a.scope_id ?? organizationId}`,
        userId: a.userId ?? a.user_id,
        roleCode: a.roleCode ?? a.role_code,
        scopeType: a.scopeType ?? a.scope_type,
        scopeId: a.scopeId ?? a.scope_id ?? organizationId,
        organizationId: a.organizationId ?? organizationId,
        branchId: a.branchId ?? a.branch_id ?? null,
        grantedAt: a.grantedAt ?? a.appointed_at,
        grantedByUserId: a.grantedByUserId ?? null,
        isOwner: Boolean(a.isOwner ?? a.is_owner),
        email: a.email,
        name: a.name ?? a.email,
      }));
    },

    revokeAdministrator: (
      organizationId: string,
      userId: string,
      roleCodeOrReason?: string,
      scopeType?: string,
      scopeId?: string
    ): Promise<{ success: boolean; message: string }> => {
      const bodyPayload = scopeType
        ? { role_code: roleCodeOrReason, scope_type: scopeType, scope_id: scopeId }
        : { reason: roleCodeOrReason };
      return this.request<{ success: boolean; message: string }>(
        `/organizations/${organizationId}/administrators/${userId}/revoke`,
        'POST',
        bodyPayload
      );
    },

    issueInvitation: (
      organizationId: string,
      payload: InviteAdministratorRequest
    ): Promise<IssueInvitationResponse> => {
      return this.request<IssueInvitationResponse>(
        `/organizations/${organizationId}/invitations`,
        'POST',
        payload
      );
    },

    listInvitations: async (
      organizationId: string,
      status?: string
    ): Promise<InvitationDTO[]> => {
      const query = status ? `?status=${encodeURIComponent(status)}` : '';
      const raw = await this.request<any>(
        `/organizations/${organizationId}/invitations${query}`
      );
      if (Array.isArray(raw)) {
        return raw;
      }
      const items = Array.isArray(raw?.invitations) ? raw.invitations : [];
      return items.map((i: any) => ({
        id: i.id,
        organizationId: i.organizationId ?? i.organization_id,
        branchId: i.branchId ?? i.branch_id ?? null,
        recipientEmail: i.recipientEmail ?? i.recipient_email,
        intendedRole: i.intendedRole ?? i.intended_role,
        scopeType: i.scopeType ?? i.scope_type,
        scopeId: i.scopeId ?? i.scope_id ?? organizationId,
        status: i.status,
        expiresAt: i.expiresAt ?? i.expires_at,
        createdAt: i.createdAt ?? i.created_at,
        invitedByUserId: i.invitedByUserId ?? i.invited_by_user_id,
        personalMessage: i.personalMessage ?? i.personal_message ?? null,
        acceptedAt: i.acceptedAt ?? i.accepted_at ?? null,
        acceptedByUserId: i.acceptedByUserId ?? i.accepted_by_user_id ?? null,
        revokedAt: i.revokedAt ?? i.revoked_at ?? null,
        revokedByUserId: i.revokedByUserId ?? i.revoked_by_user_id ?? null,
      }));
    },

    getInvitation: (
      organizationId: string,
      invitationId: string
    ): Promise<InvitationDTO> => {
      return this.request<InvitationDTO>(
        `/organizations/${organizationId}/invitations/${invitationId}`
      );
    },

    resendInvitation: (
      organizationId: string,
      invitationId: string,
      payload?: ResendInvitationRequest
    ): Promise<ResendInvitationResponse> => {
      return this.request<ResendInvitationResponse>(
        `/organizations/${organizationId}/invitations/${invitationId}/resend`,
        'POST',
        payload || {}
      );
    },

    revokeInvitation: (
      organizationId: string,
      invitationId: string,
      payload?: RevokeInvitationRequest
    ): Promise<InvitationDTO> => {
      return this.request<InvitationDTO>(
        `/organizations/${organizationId}/invitations/${invitationId}/revoke`,
        'POST',
        payload || {}
      );
    },

    listOwners: async (organizationId: string): Promise<OrganizationOwnerDTO[]> => {
      const raw = await this.request<any>(
        `/organizations/${organizationId}/owners`
      );
      if (Array.isArray(raw)) {
        return raw;
      }
      const items = Array.isArray(raw?.owners) ? raw.owners : [];
      return items.map((o: any) => ({
        id: o.id,
        organizationId: o.organizationId ?? o.organization_id,
        userId: o.userId ?? o.user_id,
        status: o.status,
        isPrimaryRepresentative: Boolean(
          o.isPrimaryRepresentative ?? o.is_primary_representative
        ),
        appointedByUserId: o.appointedByUserId ?? o.appointed_by_user_id ?? null,
        appointedAt: o.appointedAt ?? o.appointed_at,
        removedAt: o.removedAt ?? o.removed_at ?? null,
      }));
    },

    appointOwner: async (
      organizationId: string,
      payload: AppointOwnerRequest
    ): Promise<OrganizationOwnerDTO> => {
      const o = await this.request<any>(
        `/organizations/${organizationId}/owners`,
        'POST',
        payload
      );
      return {
        id: o.id,
        organizationId: o.organizationId ?? o.organization_id,
        userId: o.userId ?? o.user_id,
        status: o.status,
        isPrimaryRepresentative: Boolean(
          o.isPrimaryRepresentative ?? o.is_primary_representative
        ),
        appointedByUserId: o.appointedByUserId ?? o.appointed_by_user_id ?? null,
        appointedAt: o.appointedAt ?? o.appointed_at,
        removedAt: o.removedAt ?? o.removed_at ?? null,
      };
    },

    removeOwner: (
      organizationId: string,
      payload: RemoveOwnerRequest
    ): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>(
        `/organizations/${organizationId}/owners/remove`,
        'POST',
        payload
      );
    },

    setPrimaryRepresentative: async (
      organizationId: string,
      payload: SetPrimaryRepresentativeRequest
    ): Promise<OrganizationOwnerDTO> => {
      const o = await this.request<any>(
        `/organizations/${organizationId}/owners/primary`,
        'POST',
        payload
      );
      return {
        id: o.id,
        organizationId: o.organizationId ?? o.organization_id,
        userId: o.userId ?? o.user_id,
        status: o.status,
        isPrimaryRepresentative: Boolean(
          o.isPrimaryRepresentative ?? o.is_primary_representative
        ),
        appointedByUserId: o.appointedByUserId ?? o.appointed_by_user_id ?? null,
        appointedAt: o.appointedAt ?? o.appointed_at,
        removedAt: o.removedAt ?? o.removed_at ?? null,
      };
    },

    getPolicy: async (organizationId: string): Promise<GovernancePolicyDTO> => {
      const p = await this.request<any>(
        `/organizations/${organizationId}/governance/policy`
      );
      return {
        id: p.id,
        organizationId: p.organizationId ?? p.organization_id,
        approvalMode:
          p.approvalMode ??
          (p.approval_mode === 'single_approver' ? 'single' : p.approval_mode),
        requiredQuorum: p.requiredQuorum ?? p.min_approvers ?? 1,
        allowTransferWithoutPlatformApproval: Boolean(
          p.allowTransferWithoutPlatformApproval ??
            (p.require_platform_admin_approval === undefined
              ? false
              : !p.require_platform_admin_approval)
        ),
        version: p.version ?? p.policy_version ?? 1,
        createdAt: p.createdAt ?? p.created_at ?? new Date().toISOString(),
        updatedAt: p.updatedAt ?? p.updated_at ?? new Date().toISOString(),
      };
    },

    updatePolicy: async (
      organizationId: string,
      payload: UpdatePolicyRequest
    ): Promise<GovernancePolicyDTO> => {
      const p = await this.request<any>(
        `/organizations/${organizationId}/governance/policy`,
        'PUT',
        payload
      );
      return {
        id: p.id,
        organizationId: p.organizationId ?? p.organization_id,
        approvalMode:
          p.approvalMode ??
          (p.approval_mode === 'single_approver' ? 'single' : p.approval_mode),
        requiredQuorum: p.requiredQuorum ?? p.min_approvers ?? 1,
        allowTransferWithoutPlatformApproval: Boolean(
          p.allowTransferWithoutPlatformApproval ??
            (p.require_platform_admin_approval === undefined
              ? false
              : !p.require_platform_admin_approval)
        ),
        version: p.version ?? p.policy_version ?? 1,
        createdAt: p.createdAt ?? p.created_at ?? new Date().toISOString(),
        updatedAt: p.updatedAt ?? p.updated_at ?? new Date().toISOString(),
      };
    },

    initiateTransfer: async (
      organizationId: string,
      payload: InitiateTransferRequest
    ): Promise<OwnershipTransferDTO> => {
      const t = await this.request<any>(
        `/organizations/${organizationId}/governance/transfers`,
        'POST',
        payload
      );
      return {
        id: t.id,
        organizationId: t.organizationId ?? t.organization_id,
        currentOwnerUserId: t.currentOwnerUserId ?? t.current_owner_id,
        proposedOwnerUserId: t.proposedOwnerUserId ?? t.proposed_owner_id,
        status: t.status,
        reason: t.reason,
        approvalMode:
          t.approvalMode ??
          (t.approval_mode === 'single_approver' ? 'single' : t.approval_mode),
        governancePolicyVersion: t.governancePolicyVersion ?? t.policy_version ?? 1,
        initiatedAt: t.initiatedAt ?? t.submitted_at,
        completedAt: t.completedAt ?? t.completed_at ?? null,
        approvals: Array.isArray(t.approvals) ? t.approvals : [],
      };
    },

    listTransfers: async (
      organizationId: string,
      status?: string
    ): Promise<OwnershipTransferDTO[]> => {
      const query = status ? `?status=${encodeURIComponent(status)}` : '';
      const raw = await this.request<any>(
        `/organizations/${organizationId}/governance/transfers${query}`
      );
      if (Array.isArray(raw)) {
        return raw;
      }
      const items = Array.isArray(raw?.transfers) ? raw.transfers : [];
      return items.map((t: any) => ({
        id: t.id,
        organizationId: t.organizationId ?? t.organization_id,
        currentOwnerUserId: t.currentOwnerUserId ?? t.current_owner_id,
        proposedOwnerUserId: t.proposedOwnerUserId ?? t.proposed_owner_id,
        status: t.status,
        reason: t.reason,
        approvalMode:
          t.approvalMode ??
          (t.approval_mode === 'single_approver' ? 'single' : t.approval_mode),
        governancePolicyVersion: t.governancePolicyVersion ?? t.policy_version ?? 1,
        initiatedAt: t.initiatedAt ?? t.submitted_at,
        completedAt: t.completedAt ?? t.completed_at ?? null,
        approvals: Array.isArray(t.approvals) ? t.approvals : [],
      }));
    },

    getTransfer: async (
      organizationId: string,
      transferId: string
    ): Promise<OwnershipTransferDTO> => {
      const t = await this.request<any>(
        `/organizations/${organizationId}/governance/transfers/${transferId}`
      );
      return {
        id: t.id,
        organizationId: t.organizationId ?? t.organization_id,
        currentOwnerUserId: t.currentOwnerUserId ?? t.current_owner_id,
        proposedOwnerUserId: t.proposedOwnerUserId ?? t.proposed_owner_id,
        status: t.status,
        reason: t.reason,
        approvalMode:
          t.approvalMode ??
          (t.approval_mode === 'single_approver' ? 'single' : t.approval_mode),
        governancePolicyVersion: t.governancePolicyVersion ?? t.policy_version ?? 1,
        initiatedAt: t.initiatedAt ?? t.submitted_at,
        completedAt: t.completedAt ?? t.completed_at ?? null,
        approvals: Array.isArray(t.approvals) ? t.approvals : [],
      };
    },

    reviewTransfer: async (
      organizationId: string,
      transferId: string,
      payload: ReviewTransferRequest
    ): Promise<OwnershipTransferDTO> => {
      const t = await this.request<any>(
        `/organizations/${organizationId}/governance/transfers/${transferId}/review`,
        'POST',
        payload
      );
      return {
        id: t.id,
        organizationId: t.organizationId ?? t.organization_id,
        currentOwnerUserId: t.currentOwnerUserId ?? t.current_owner_id,
        proposedOwnerUserId: t.proposedOwnerUserId ?? t.proposed_owner_id,
        status: t.status,
        reason: t.reason,
        approvalMode:
          t.approvalMode ??
          (t.approval_mode === 'single_approver' ? 'single' : t.approval_mode),
        governancePolicyVersion: t.governancePolicyVersion ?? t.policy_version ?? 1,
        initiatedAt: t.initiatedAt ?? t.submitted_at,
        completedAt: t.completedAt ?? t.completed_at ?? null,
        approvals: Array.isArray(t.approvals) ? t.approvals : [],
      };
    },

    withdrawTransfer: (
      organizationId: string,
      transferId: string
    ): Promise<OwnershipTransferDTO> => {
      return this.request<OwnershipTransferDTO>(
        `/organizations/${organizationId}/governance/transfers/${transferId}/withdraw`,
        'POST',
        {}
      );
    },

    platformReviewTransfer: (
      transferId: string,
      payload: ReviewTransferRequest
    ): Promise<OwnershipTransferDTO> => {
      return this.request<OwnershipTransferDTO>(
        `/platform/governance/transfers/${transferId}/review`,
        'POST',
        payload
      );
    },

    listHistory: (
      organizationId: string,
      limit = 50,
      offset = 0
    ): Promise<GovernanceHistoryDTO[]> => {
      return this.request<GovernanceHistoryDTO[]>(
        `/organizations/${organizationId}/governance/history?limit=${limit}&offset=${offset}`
      );
    },
  };

  // ============================================================================
  // Public Invitation Acceptance & Password Setup (WP6-C)
  // ============================================================================

  public readonly invitations = {
    getDetails: (tokenOrPayload: string | { token: string }): Promise<InvitationDetailsResponse> => {
      const body = typeof tokenOrPayload === 'string' ? { token: tokenOrPayload } : tokenOrPayload;
      return this.request<InvitationDetailsResponse>(
        '/invitations/details',
        'POST',
        body
      );
    },

    accept: (payloadOrToken: AcceptInvitationRequest | string): Promise<AcceptInvitationResponse> => {
      const body = typeof payloadOrToken === 'string' ? { token: payloadOrToken } : payloadOrToken;
      return this.request<AcceptInvitationResponse>(
        '/invitations/accept',
        'POST',
        body
      );
    },

    setupPassword: (
      payload: SetupInvitedPasswordRequest
    ): Promise<SetupInvitedPasswordResponse> => {
      return this.request<SetupInvitedPasswordResponse>(
        '/auth/invitation/setup-password',
        'POST',
        payload
      );
    },
  };

  // ============================================================================
  // Mobile OTP Authentication (WP5-C)
  // ============================================================================

  public readonly mobileAuth = {
    requestOtp: (phone: string): Promise<{ success: boolean; message: string }> => {
      return this.request<{ success: boolean; message: string }>(
        '/auth/otp/request',
        'POST',
        { phone_number: phone }
      );
    },

    verifyOtp: (
      phone: string,
      code: string
    ): Promise<{ success: boolean; user_id: string; session_token?: string }> => {
      return this.request<{ success: boolean; user_id: string; session_token?: string }>(
        '/auth/otp/verify',
        'POST',
        { phone_number: phone, code }
      );
    },
  };

  // ============================================================================
  // NGO Onboarding & Applicant Workspace (WP6-B)
  // ============================================================================

  public readonly onboarding = {
    registerApplicant: (payload: ApplicantRegistrationRequest): Promise<ApplicantRegistrationResponse> => {
      return this.registerApplicant(payload);
    },

    verifyApplicantEmail: (payload: ApplicantEmailVerifyRequest): Promise<ApplicantEmailVerifyResponse> => {
      return this.verifyApplicantEmail(payload);
    },

    listMyApplications: (): Promise<OnboardingApplicationSummary[]> => {
      return this.listMyApplications();
    },

    createDraft: (payload: ApplicationDraftCreateRequest): Promise<ApplicationDetail> => {
      return this.createDraftApplication(payload);
    },

    getApplication: (applicationId: string): Promise<ApplicationDetail> => {
      return this.getApplication(applicationId);
    },

    updateDraft: (applicationId: string, payload: ApplicationDraftUpdateRequest): Promise<ApplicationDetail> => {
      return this.updateDraftApplication(applicationId, payload);
    },

    uploadDocument: (applicationId: string, payload: DocumentUploadRequest): Promise<DocumentResponse> => {
      return this.uploadDocument(applicationId, payload);
    },

    deleteDocument: (applicationId: string, documentId: string): Promise<void> => {
      return this.deleteDocument(applicationId, documentId);
    },

    getDocumentDownloadUrl: (applicationId: string, documentId: string): string => {
      return this.getDocumentDownloadUrl(applicationId, documentId);
    },

    submitApplication: (applicationId: string, submissionNotes?: string): Promise<ApplicationRevision> => {
      return this.submitApplication(applicationId, submissionNotes);
    },

    resubmitApplication: (applicationId: string, submissionNotes?: string): Promise<ApplicationRevision> => {
      return this.resubmitApplication(applicationId, submissionNotes);
    },

    withdrawApplication: (applicationId: string, reason?: string): Promise<ApplicationDetail> => {
      return this.withdrawApplication(applicationId, reason);
    },

    listApplicationsForReview: (params?: {
      status?: string;
      category?: string;
      state?: string;
      district?: string;
      search?: string;
      page?: number;
      pageSize?: number;
    }): Promise<PaginatedApplications> => {
      return this.listApplicationsForReview(params);
    },

    getAdminApplicationReviewBundle: (applicationId: string): Promise<ApplicationDetail> => {
      return this.getAdminApplicationReviewBundle(applicationId);
    },

    approveApplication: (applicationId: string, payload: ReviewApproveRequest): Promise<ApplicationDetail> => {
      return this.approveApplication(applicationId, payload);
    },

    requestApplicationCorrection: (applicationId: string, payload: CorrectionRequestPayload): Promise<ApplicationDetail> => {
      return this.requestApplicationCorrection(applicationId, payload);
    },

    rejectApplication: (applicationId: string, payload: ReviewRejectRequest): Promise<ApplicationDetail> => {
      return this.rejectApplication(applicationId, payload);
    },
  };

  // ============================================================================
  // Direct Convenience Delegates (WP6-B Applicant & Onboarding)
  // ============================================================================

  async registerApplicant(payload: ApplicantRegistrationRequest): Promise<ApplicantRegistrationResponse> {
    return this.request<ApplicantRegistrationResponse>('/onboarding/register', 'POST', payload);
  }

  async verifyApplicantEmail(payload: ApplicantEmailVerifyRequest): Promise<ApplicantEmailVerifyResponse> {
    return this.request<ApplicantEmailVerifyResponse>('/onboarding/verify-email', 'POST', payload);
  }

  async listMyApplications(): Promise<OnboardingApplicationSummary[]> {
    return this.request<OnboardingApplicationSummary[]>('/onboarding/applications/mine', 'GET');
  }

  async createDraftApplication(payload: ApplicationDraftCreateRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>('/onboarding/applications', 'POST', payload);
  }

  async getApplication(applicationId: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/applications/${applicationId}`, 'GET');
  }

  async updateDraftApplication(applicationId: string, payload: ApplicationDraftUpdateRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/applications/${applicationId}`, 'PUT', payload);
  }

  async uploadDocument(applicationId: string, payload: DocumentUploadRequest): Promise<DocumentResponse> {
    return this.request<DocumentResponse>(`/onboarding/applications/${applicationId}/documents`, 'POST', payload);
  }

  async deleteDocument(applicationId: string, documentId: string): Promise<void> {
    return this.request<void>(`/onboarding/applications/${applicationId}/documents/${documentId}`, 'DELETE');
  }

  getDocumentDownloadUrl(applicationId: string, documentId: string): string {
    const cleanBase = this.baseUrl.replace(/\/+$/, '');
    const prefix = cleanBase.endsWith('/api/v1') ? '' : '/api/v1';
    return `${cleanBase}${prefix}/onboarding/applications/${applicationId}/documents/${documentId}/download`;
  }

  async submitApplication(applicationId: string, submissionNotes?: string): Promise<ApplicationRevision> {
    return this.request<ApplicationRevision>(`/onboarding/applications/${applicationId}/submit`, 'POST', {
      submission_notes: submissionNotes,
    });
  }

  async resubmitApplication(applicationId: string, submissionNotes?: string): Promise<ApplicationRevision> {
    return this.request<ApplicationRevision>(`/onboarding/applications/${applicationId}/resubmit`, 'POST', {
      submission_notes: submissionNotes,
    });
  }

  async withdrawApplication(applicationId: string, reason?: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/applications/${applicationId}/withdraw`, 'POST', {
      reason,
    });
  }

  async listApplicationsForReview(params: {
    status?: string;
    category?: string;
    state?: string;
    district?: string;
    search?: string;
    page?: number;
    pageSize?: number;
  } = {}): Promise<PaginatedApplications> {
    const qs = new URLSearchParams();
    if (params.status) qs.set('status', params.status);
    if (params.category) qs.set('category', params.category);
    if (params.state) qs.set('state', params.state);
    if (params.district) qs.set('district', params.district);
    if (params.search) qs.set('search', params.search);
    if (params.page) qs.set('page', String(params.page));
    if (params.pageSize) qs.set('page_size', String(params.pageSize));
    const query = qs.toString();
    return this.request<PaginatedApplications>(`/onboarding/admin/applications${query ? `?${query}` : ''}`, 'GET');
  }

  async getAdminApplicationReviewBundle(applicationId: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}`, 'GET');
  }

  async approveApplication(applicationId: string, payload: ReviewApproveRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}/approve`, 'POST', payload);
  }

  async requestApplicationCorrection(applicationId: string, payload: CorrectionRequestPayload): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}/request-correction`, 'POST', payload);
  }

  async rejectApplication(applicationId: string, payload: ReviewRejectRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}/reject`, 'POST', payload);
  }

  // ============================================================================
  // Direct Convenience Delegates (Auth & Session)
  // ============================================================================

  async login(payload: { email?: string; identifier?: string; password?: string; client_type?: string; scope?: any }): Promise<PasswordLoginResponse> {
    return this.auth.login(payload);
  }

  async verifyMfa(payload: { challenge_token: string; code?: string; totp_code?: string }): Promise<any> {
    return this.auth.verifyMfa(payload);
  }

  async verifyMfaRecovery(payload: { challenge_token: string; recovery_code?: string; code?: string }): Promise<any> {
    return this.auth.verifyMfaRecovery(payload);
  }

  async logout(): Promise<{ status?: string; success?: boolean; message: string }> {
    return this.auth.logout();
  }

  async getSession(): Promise<SessionMetadata> {
    return this.auth.getSession();
  }

  async getCurrentSession(): Promise<SessionMetadata> {
    return this.auth.getSession();
  }

  async requestPasswordReset(payload: { email: string }): Promise<{ success: boolean; message: string }> {
    return this.auth.requestPasswordReset(payload);
  }

  async confirmPasswordReset(payload: { token: string; new_password: string }): Promise<{ success: boolean; message: string }> {
    return this.auth.confirmPasswordReset(payload);
  }

  // ============================================================================
  // Direct Convenience Delegates (WP6-A Organizations & Branches)
  // ============================================================================

  async listOrganizations(params?: any): Promise<OrganizationListResponse> {
    return this.organizations.list(params);
  }

  async getOrganization(id: string): Promise<Organization> {
    return this.organizations.get(id);
  }

  async getOrganizationSummary(id: string): Promise<OrganizationSummary> {
    return this.organizations.getSummary(id);
  }

  async getOrganizationCapabilities(organizationId: string): Promise<OrganizationCapabilities> {
    return this.organizations.getCapabilities(organizationId);
  }

  async getBranchCapabilities(branchId: string): Promise<BranchCapabilities> {
    return this.branches.getCapabilities(branchId);
  }

  async updateOrganization(id: string, input: OrganizationUpdateInput): Promise<Organization> {
    return this.organizations.update(id, input);
  }

  async listBranches(organizationId: string, params?: any): Promise<BranchListResponse> {
    return this.organizations.getBranches(organizationId, params);
  }

  async getBranch(organizationId: string, branchId: string): Promise<Branch> {
    return this.branches.get(branchId);
  }

  async createBranch(organizationId: string, input: BranchCreateInput): Promise<Branch> {
    return this.organizations.createBranch(organizationId, input);
  }

  async updateBranch(organizationId: string, branchId: string, input: BranchUpdateInput): Promise<Branch> {
    return this.branches.update(branchId, input);
  }

  async updateBranchStatus(
    organizationId: string,
    branchId: string,
    input: BranchStatusUpdateInput | BranchOperationalStatus
  ): Promise<Branch> {
    const status = typeof input === 'string' ? input : input.operational_status;
    return this.branches.updateStatus(branchId, status as BranchOperationalStatus);
  }

  // ============================================================================
  // Direct Convenience Delegates (WP6-C Governance & Invitations)
  // ============================================================================

  async listAdministrators(organizationId: string, status?: string, scopeType?: string): Promise<AdministratorDTO[]> {
    return this.governance.listAdministrators(organizationId, status, scopeType);
  }

  async revokeAdministrator(
    organizationId: string,
    userId: string,
    roleCodeOrReason?: string,
    scopeType?: string,
    scopeId?: string
  ): Promise<{ success: boolean; message: string }> {
    return this.governance.revokeAdministrator(organizationId, userId, roleCodeOrReason, scopeType, scopeId);
  }

  async listInvitations(organizationId: string, status?: string): Promise<InvitationDTO[]> {
    return this.governance.listInvitations(organizationId, status);
  }

  async getInvitation(organizationId: string, invitationId: string): Promise<InvitationDTO> {
    return this.governance.getInvitation(organizationId, invitationId);
  }

  async issueInvitation(organizationId: string, payload: InviteAdministratorRequest): Promise<IssueInvitationResponse> {
    return this.governance.issueInvitation(organizationId, payload);
  }

  async resendInvitation(organizationId: string, invitationId: string, payload?: ResendInvitationRequest): Promise<ResendInvitationResponse> {
    return this.governance.resendInvitation(organizationId, invitationId, payload);
  }

  async revokeInvitation(organizationId: string, invitationId: string, payload?: RevokeInvitationRequest): Promise<InvitationDTO> {
    return this.governance.revokeInvitation(organizationId, invitationId, payload);
  }

  async getInvitationDetails(token: string): Promise<InvitationDetailsResponse> {
    return this.invitations.getDetails(token);
  }

  async acceptInvitation(payloadOrToken: AcceptInvitationRequest | string): Promise<AcceptInvitationResponse> {
    return this.invitations.accept(payloadOrToken);
  }

  async setupInvitedPassword(payload: SetupInvitedPasswordRequest): Promise<SetupInvitedPasswordResponse> {
    return this.invitations.setupPassword(payload);
  }

  async listOwners(organizationId: string): Promise<OrganizationOwnerDTO[]> {
    return this.governance.listOwners(organizationId);
  }

  async appointOwner(organizationId: string, payload: AppointOwnerRequest): Promise<OrganizationOwnerDTO> {
    return this.governance.appointOwner(organizationId, payload);
  }

  async removeOwner(organizationId: string, payload: RemoveOwnerRequest): Promise<{ success: boolean; message: string }> {
    return this.governance.removeOwner(organizationId, payload);
  }

  async setPrimaryRepresentative(organizationId: string, payload: SetPrimaryRepresentativeRequest): Promise<OrganizationOwnerDTO> {
    return this.governance.setPrimaryRepresentative(organizationId, payload);
  }

  async listTransfers(organizationId: string, status?: string): Promise<OwnershipTransferDTO[]> {
    return this.governance.listTransfers(organizationId, status);
  }

  async getTransfer(organizationId: string, transferId: string): Promise<OwnershipTransferDTO> {
    return this.governance.getTransfer(organizationId, transferId);
  }

  async initiateTransfer(organizationId: string, payload: InitiateTransferRequest): Promise<OwnershipTransferDTO> {
    return this.governance.initiateTransfer(organizationId, payload);
  }

  async reviewTransfer(organizationId: string, transferId: string, payload: ReviewTransferRequest): Promise<OwnershipTransferDTO> {
    return this.governance.reviewTransfer(organizationId, transferId, payload);
  }

  async withdrawTransfer(organizationId: string, transferId: string): Promise<OwnershipTransferDTO> {
    return this.governance.withdrawTransfer(organizationId, transferId);
  }

  async getGovernancePolicy(organizationId: string): Promise<GovernancePolicyDTO> {
    return this.governance.getPolicy(organizationId);
  }

  async updateGovernancePolicy(organizationId: string, payload: UpdatePolicyRequest): Promise<GovernancePolicyDTO> {
    return this.governance.updatePolicy(organizationId, payload);
  }

  async listGovernanceHistory(organizationId: string, limit = 50, offset = 0): Promise<GovernanceHistoryDTO[]> {
    return this.governance.listHistory(organizationId, limit, offset);
  }
}

export const UniteCareApiClient = ApiClient;
export type UniteCareApiClient = ApiClient;
