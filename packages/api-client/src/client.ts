/**
 * Consolidated UniteCare API Client SDK
 * Combines WP6-A (Organizations & Branches), WP6-B (Onboarding & Verification),
 * and WP6-C (Governance, Ownership & Invitations).
 */

import { ApiError, AuthenticationError, ForbiddenError, NotFoundError, UnauthorizedError, ValidationError } from './errors.js';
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
  OrganizationSummary,
  OrganizationUpdateInput,
  OwnershipTransferDTO,
  PaginatedApplications,
  PasswordLoginResponse,
  RemoveOwnerRequest,
  ResendInvitationRequest,
  ResendInvitationResponse,
  ReviewApproveRequest,
  ReviewRejectRequest,
  ReviewTransferRequest,
  RevokeInvitationRequest,
  SessionMetadata,
  SetPrimaryRepresentativeRequest,
  SetupInvitedPasswordRequest,
  SetupInvitedPasswordResponse,
  UpdatePolicyRequest,
} from './types.js';

export interface ApiClientOptions {
  baseUrl?: string;
  bearerToken?: string | null;
  getBearerToken?: () => string | null;
  getAuthToken?: () => string | null;
  getCsrfToken?: () => string | null;
  fetchFn?: typeof fetch;
}

export class UniteCareApiClient {
  private baseUrl: string;
  private bearerToken: string | null = null;
  private getBearerTokenFn?: () => string | null;
  private getCsrfTokenFn?: () => string | null;
  private fetchFn: typeof fetch;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = (options.baseUrl || (typeof process !== 'undefined' && process.env?.NEXT_PUBLIC_API_URL) || 'http://localhost:8000/api/v1').replace(/\/+$/, '');
    this.bearerToken = options.bearerToken ?? null;
    this.getBearerTokenFn = options.getBearerToken || options.getAuthToken;
    this.getCsrfTokenFn = options.getCsrfToken;
    const defaultFetch =
      typeof window !== 'undefined'
        ? window.fetch.bind(window)
        : typeof globalThis !== 'undefined' && (globalThis as any).fetch
          ? (globalThis as any).fetch.bind(globalThis)
          : typeof fetch !== 'undefined'
            ? fetch
            : (url: any, init: any) => Promise.reject(new Error('Fetch API not available'));
    this.fetchFn = options.fetchFn || defaultFetch;
  }

  setBearerToken(token: string | null): void {
    this.bearerToken = token;
  }

  private getCsrfToken(): string | null {
    if (this.getCsrfTokenFn) {
      return this.getCsrfTokenFn();
    }
    if (typeof document !== 'undefined') {
      const matchUc = document.cookie.match(/(?:^|;\s*)uc_csrf_token=([^;]*)/);
      if (matchUc) return decodeURIComponent(matchUc[1]);
      const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/);
      if (match) return decodeURIComponent(match[1]);
      const matchCsrf = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]*)/);
      if (matchCsrf) return decodeURIComponent(matchCsrf[1]);
    }
    return null;
  }

  public async request<T>(endpoint: string, init: RequestInit = {}): Promise<T> {
    const url = `${this.baseUrl}${endpoint.startsWith('/') ? endpoint : `/${endpoint}`}`;
    const headers = new Headers(init.headers || {});

    if (!headers.has('Accept')) {
      headers.set('Accept', 'application/json');
    }

    if (init.body && typeof init.body === 'string' && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const token = this.bearerToken || (this.getBearerTokenFn ? this.getBearerTokenFn() : null);
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    const csrf = this.getCsrfToken();
    if (csrf && !headers.has('X-CSRF-Token')) {
      headers.set('X-CSRF-Token', csrf);
    }

    const response = await this.fetchFn(url, {
      ...init,
      headers,
      credentials: 'include',
    });

    if (response.status === 204) {
      return undefined as unknown as T;
    }

    let data: any = null;
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      try {
        data = await response.json();
      } catch {
        data = null;
      }
    } else {
      const text = await response.text();
      try {
        data = JSON.parse(text);
      } catch {
        data = text;
      }
    }

    if (!response.ok) {
      const message = (data && (data.detail || data.message)) || `HTTP ${response.status} Error`;
      if (response.status === 401) throw new UnauthorizedError(message, data?.detail || message, data);
      if (response.status === 403) throw new ForbiddenError(message, data?.detail || message, data);
      if (response.status === 404) throw new NotFoundError(message, data?.detail || message, data);
      if (response.status === 422 || response.status === 400) throw new ValidationError(message, data?.detail || message, data?.errors || data);
      throw new ApiError(response.status, message, data?.detail, data);
    }

    return data as T;
  }

  // ============================================================================
  // Session & Auth Operations
  // ============================================================================

  async getCurrentSession(): Promise<SessionMetadata> {
    return this.request<SessionMetadata>('/auth/sessions/current', { method: 'GET' });
  }

  // ============================================================================
  // WP6-A: Organizations & Branches
  // ============================================================================

  async listOrganizations(params: {
    category?: string;
    status?: string;
    verification_status?: string;
    search?: string;
    skip?: number;
    limit?: number;
  } = {}): Promise<OrganizationListResponse> {
    const qs = new URLSearchParams();
    if (params.category) qs.set('category', params.category);
    if (params.status) qs.set('status', params.status);
    if (params.verification_status) qs.set('verification_status', params.verification_status);
    if (params.search) qs.set('search', params.search);
    if (params.skip !== undefined) qs.set('skip', String(params.skip));
    if (params.limit !== undefined) qs.set('limit', String(params.limit));
    const query = qs.toString();
    return this.request<OrganizationListResponse>(`/organizations${query ? `?${query}` : ''}`, { method: 'GET' });
  }

  async getOrganization(id: string): Promise<Organization> {
    return this.request<Organization>(`/organizations/${id}`, { method: 'GET' });
  }

  async getOrganizationSummary(id: string): Promise<OrganizationSummary> {
    return this.request<OrganizationSummary>(`/organizations/${id}/summary`, { method: 'GET' });
  }

  async getOrganizationCapabilities(organizationId: string): Promise<OrganizationCapabilities> {
    return this.request<OrganizationCapabilities>(`/organizations/${organizationId}/capabilities`, { method: 'GET' });
  }

  async getBranchCapabilities(branchId: string): Promise<BranchCapabilities> {
    return this.request<BranchCapabilities>(`/branches/${branchId}/capabilities`, { method: 'GET' });
  }

  async updateOrganization(id: string, input: OrganizationUpdateInput): Promise<Organization> {
    return this.request<Organization>(`/organizations/${id}`, {
      method: 'PUT',
      body: JSON.stringify(input),
    });
  }

  async listBranches(organizationId: string, params: {
    operational_status?: string;
    search?: string;
    skip?: number;
    limit?: number;
  } = {}): Promise<BranchListResponse> {
    const qs = new URLSearchParams();
    if (params.operational_status) qs.set('operational_status', params.operational_status);
    if (params.search) qs.set('search', params.search);
    if (params.skip !== undefined) qs.set('skip', String(params.skip));
    if (params.limit !== undefined) qs.set('limit', String(params.limit));
    const query = qs.toString();
    return this.request<BranchListResponse>(`/organizations/${organizationId}/branches${query ? `?${query}` : ''}`, { method: 'GET' });
  }

  async getBranch(organizationId: string, branchId: string): Promise<Branch> {
    return this.request<Branch>(`/organizations/${organizationId}/branches/${branchId}`, { method: 'GET' });
  }

  async createBranch(organizationId: string, input: BranchCreateInput): Promise<Branch> {
    return this.request<Branch>(`/organizations/${organizationId}/branches`, {
      method: 'POST',
      body: JSON.stringify(input),
    });
  }

  async updateBranch(organizationId: string, branchId: string, input: BranchUpdateInput): Promise<Branch> {
    return this.request<Branch>(`/organizations/${organizationId}/branches/${branchId}`, {
      method: 'PUT',
      body: JSON.stringify(input),
    });
  }

  async updateBranchStatus(organizationId: string, branchId: string, input: BranchStatusUpdateInput): Promise<Branch> {
    return this.request<Branch>(`/organizations/${organizationId}/branches/${branchId}/status`, {
      method: 'PUT',
      body: JSON.stringify(input),
    });
  }

  // ============================================================================
  // WP6-B: Applicant Registration & NGO Onboarding
  // ============================================================================

  async registerApplicant(payload: ApplicantRegistrationRequest): Promise<ApplicantRegistrationResponse> {
    return this.request<ApplicantRegistrationResponse>('/onboarding/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async verifyApplicantEmail(payload: ApplicantEmailVerifyRequest): Promise<ApplicantEmailVerifyResponse> {
    return this.request<ApplicantEmailVerifyResponse>('/onboarding/verify-email', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async listMyApplications(): Promise<OnboardingApplicationSummary[]> {
    return this.request<OnboardingApplicationSummary[]>('/onboarding/applications/mine', {
      method: 'GET',
    });
  }

  async createDraftApplication(payload: ApplicationDraftCreateRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>('/onboarding/applications', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async getApplication(applicationId: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/applications/${applicationId}`, {
      method: 'GET',
    });
  }

  async updateDraftApplication(applicationId: string, payload: ApplicationDraftUpdateRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/applications/${applicationId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }

  async uploadDocument(applicationId: string, payload: DocumentUploadRequest): Promise<DocumentResponse> {
    return this.request<DocumentResponse>(`/onboarding/applications/${applicationId}/documents`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async deleteDocument(applicationId: string, documentId: string): Promise<void> {
    return this.request<void>(`/onboarding/applications/${applicationId}/documents/${documentId}`, {
      method: 'DELETE',
    });
  }

  getDocumentDownloadUrl(applicationId: string, documentId: string): string {
    return `${this.baseUrl}/onboarding/applications/${applicationId}/documents/${documentId}/download`;
  }

  async submitApplication(applicationId: string, submissionNotes?: string): Promise<ApplicationRevision> {
    return this.request<ApplicationRevision>(`/onboarding/applications/${applicationId}/submit`, {
      method: 'POST',
      body: JSON.stringify({ submission_notes: submissionNotes }),
    });
  }

  async resubmitApplication(applicationId: string, submissionNotes?: string): Promise<ApplicationRevision> {
    return this.request<ApplicationRevision>(`/onboarding/applications/${applicationId}/resubmit`, {
      method: 'POST',
      body: JSON.stringify({ submission_notes: submissionNotes }),
    });
  }

  async withdrawApplication(applicationId: string, reason?: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/applications/${applicationId}/withdraw`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    });
  }

  // ============================================================================
  // WP6-B: Platform Admin Application Review Workspace
  // ============================================================================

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
    return this.request<PaginatedApplications>(`/onboarding/admin/applications${query ? `?${query}` : ''}`, {
      method: 'GET',
    });
  }

  async getAdminApplicationReviewBundle(applicationId: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}`, {
      method: 'GET',
    });
  }

  async approveApplication(applicationId: string, payload: ReviewApproveRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async requestApplicationCorrection(applicationId: string, payload: CorrectionRequestPayload): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}/request-correction`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async rejectApplication(applicationId: string, payload: ReviewRejectRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(`/onboarding/admin/applications/${applicationId}/reject`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  // ============================================================================
  // WP6-C: Governance, Ownership & Invitations
  // ============================================================================

  async listAdministrators(organizationId: string, status?: string, scopeType?: string): Promise<AdministratorDTO[]> {
    const qs = new URLSearchParams();
    if (status) qs.set('status', status);
    if (scopeType) qs.set('scope_type', scopeType);
    const query = qs.toString();
    const res = await this.request<any>(`/organizations/${organizationId}/administrators${query ? `?${query}` : ''}`, {
      method: 'GET',
    });
    return Array.isArray(res) ? res : res.administrators || [];
  }

  async revokeAdministrator(organizationId: string, userId: string, reason?: string): Promise<void> {
    return this.request<void>(`/organizations/${organizationId}/administrators/${userId}/revoke`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    });
  }

  async listInvitations(organizationId: string, status?: string): Promise<InvitationDTO[]> {
    const qs = status ? `?status=${encodeURIComponent(status)}` : '';
    const res = await this.request<any>(`/organizations/${organizationId}/invitations${qs}`, {
      method: 'GET',
    });
    return Array.isArray(res) ? res : res.invitations || [];
  }

  async getInvitation(organizationId: string, invitationId: string): Promise<InvitationDTO> {
    return this.request<InvitationDTO>(`/organizations/${organizationId}/invitations/${invitationId}`, {
      method: 'GET',
    });
  }

  async issueInvitation(organizationId: string, payload: InviteAdministratorRequest): Promise<IssueInvitationResponse> {
    return this.request<IssueInvitationResponse>(`/organizations/${organizationId}/invitations`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async resendInvitation(organizationId: string, invitationId: string, payload: ResendInvitationRequest = {}): Promise<ResendInvitationResponse> {
    return this.request<ResendInvitationResponse>(`/organizations/${organizationId}/invitations/${invitationId}/resend`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async revokeInvitation(organizationId: string, invitationId: string, payload: RevokeInvitationRequest = {}): Promise<void> {
    return this.request<void>(`/organizations/${organizationId}/invitations/${invitationId}/revoke`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async getInvitationDetails(token: string): Promise<InvitationDetailsResponse> {
    return this.request<InvitationDetailsResponse>('/invitations/details', {
      method: 'POST',
      body: JSON.stringify({ token }),
    });
  }

  async acceptInvitation(payload: AcceptInvitationRequest): Promise<AcceptInvitationResponse> {
    return this.request<AcceptInvitationResponse>('/invitations/accept', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async setupInvitedPassword(payload: SetupInvitedPasswordRequest): Promise<SetupInvitedPasswordResponse> {
    return this.request<SetupInvitedPasswordResponse>('/auth/invitations/setup-password', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async listOwners(organizationId: string): Promise<OrganizationOwnerDTO[]> {
    const res = await this.request<any>(`/organizations/${organizationId}/owners`, {
      method: 'GET',
    });
    return Array.isArray(res) ? res : res.owners || [];
  }

  async appointOwner(organizationId: string, payload: AppointOwnerRequest): Promise<OrganizationOwnerDTO> {
    return this.request<OrganizationOwnerDTO>(`/organizations/${organizationId}/owners`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async removeOwner(organizationId: string, payload: RemoveOwnerRequest): Promise<void> {
    return this.request<void>(`/organizations/${organizationId}/owners/remove`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async setPrimaryRepresentative(organizationId: string, payload: SetPrimaryRepresentativeRequest): Promise<OrganizationOwnerDTO> {
    return this.request<OrganizationOwnerDTO>(`/organizations/${organizationId}/owners/primary`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async listTransfers(organizationId: string): Promise<OwnershipTransferDTO[]> {
    const res = await this.request<any>(`/organizations/${organizationId}/ownership-transfers`, {
      method: 'GET',
    });
    return Array.isArray(res) ? res : res.transfers || [];
  }

  async getTransfer(organizationId: string, transferId: string): Promise<OwnershipTransferDTO> {
    return this.request<OwnershipTransferDTO>(`/organizations/${organizationId}/ownership-transfers/${transferId}`, {
      method: 'GET',
    });
  }

  async initiateTransfer(organizationId: string, payload: InitiateTransferRequest): Promise<OwnershipTransferDTO> {
    return this.request<OwnershipTransferDTO>(`/organizations/${organizationId}/ownership-transfers`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async reviewTransfer(organizationId: string, transferId: string, payload: ReviewTransferRequest): Promise<OwnershipTransferDTO> {
    return this.request<OwnershipTransferDTO>(`/organizations/${organizationId}/ownership-transfers/${transferId}/approvals`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async withdrawTransfer(organizationId: string, transferId: string): Promise<OwnershipTransferDTO> {
    return this.request<OwnershipTransferDTO>(`/organizations/${organizationId}/ownership-transfers/${transferId}/withdraw`, {
      method: 'POST',
    });
  }

  async getGovernancePolicy(organizationId: string): Promise<GovernancePolicyDTO> {
    return this.request<GovernancePolicyDTO>(`/organizations/${organizationId}/governance-policy`, {
      method: 'GET',
    });
  }

  async updateGovernancePolicy(organizationId: string, payload: UpdatePolicyRequest): Promise<GovernancePolicyDTO> {
    return this.request<GovernancePolicyDTO>(`/organizations/${organizationId}/governance-policy`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }

  async listGovernanceHistory(organizationId: string, limit = 50, offset = 0): Promise<GovernanceHistoryDTO[]> {
    const res = await this.request<any>(`/organizations/${organizationId}/governance-history?limit=${limit}&offset=${offset}`, {
      method: 'GET',
    });
    return Array.isArray(res) ? res : res.history || [];
  }

  // ============================================================================
  // WP5 Authentication & Session Methods
  // ============================================================================

  async login(payload: { email: string; password: string; client_type?: string; scope?: any }): Promise<PasswordLoginResponse> {
    return this.request<PasswordLoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async verifyMfa(payload: { challenge_token: string; code?: string; totp_code?: string }): Promise<any> {
    const body = {
      challenge_token: payload.challenge_token,
      totp_code: payload.code || payload.totp_code,
    };
    return this.request<any>('/auth/mfa/login/verify', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  async verifyMfaRecovery(payload: { challenge_token: string; recovery_code?: string; code?: string }): Promise<any> {
    const body = {
      challenge_token: payload.challenge_token,
      recovery_code: payload.recovery_code || payload.code,
    };
    return this.request<any>('/auth/mfa/recovery/verify', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  async logout(): Promise<{ success: boolean; message: string }> {
    return this.request<{ success: boolean; message: string }>('/auth/logout', {
      method: 'POST',
    });
  }

  async getSession(): Promise<SessionMetadata> {
    return this.request<SessionMetadata>('/auth/session', {
      method: 'GET',
    });
  }

  async requestPasswordReset(payload: { email: string }): Promise<{ success: boolean; message: string }> {
    return this.request<{ success: boolean; message: string }>('/auth/password-reset/request', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async confirmPasswordReset(payload: { token: string; new_password: string }): Promise<{ success: boolean; message: string }> {
    return this.request<{ success: boolean; message: string }>('/auth/password-reset/confirm', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  // ============================================================================
  // Sub-namespace accessors for backwards compatibility with WP6-A and WP6-C
  // ============================================================================

  public get auth() {
    return {
      login: (payload: { email: string; password: string; client_type?: string }) => this.login(payload),
      logout: () => this.logout(),
      getSession: () => this.getSession(),
      requestPasswordReset: (payload: { email: string }) => this.requestPasswordReset(payload),
      confirmPasswordReset: (payload: { token: string; new_password: string }) => this.confirmPasswordReset(payload),
    };
  }

  public get invitations() {
    return {
      getDetails: (token: string) => this.getInvitationDetails(token),
      setupPassword: (payload: { token: string; password: string }) => this.setupInvitedPassword(payload),
      accept: (token: string) => this.acceptInvitation({ token }),
    };
  }

  public get organizations() {
    return {
      list: (params: Parameters<typeof this.listOrganizations>[0]) => this.listOrganizations(params),
      get: (id: string) => this.getOrganization(id),
      getMe: () => this.request<Organization>('/organizations/me', { method: 'GET' }),
      getSummary: (id: string) => this.getOrganizationSummary(id),
      update: (id: string, input: OrganizationUpdateInput) => this.updateOrganization(id, input),
      getSummary: (id: string) => this.getOrganizationSummary(id),
      getCapabilities: (id: string) => this.getOrganizationCapabilities(id),
      getBranches: (orgId: string, params?: Parameters<typeof this.listBranches>[1]) => this.listBranches(orgId, params),
      createBranch: (orgId: string, input: BranchCreateInput) => this.createBranch(orgId, input),
    };
  }

  public get branches() {
    return {
      list: (orgId: string, params: Parameters<typeof this.listBranches>[1]) => this.listBranches(orgId, params),
      get: (branchId: string, orgId?: string) => {
        if (orgId) return this.getBranch(orgId, branchId);
        return this.request<Branch>(`/branches/${branchId}`, { method: 'GET' });
      },
      getCapabilities: (branchId: string) => this.getBranchCapabilities(branchId),
      create: (orgId: string, input: BranchCreateInput) => this.createBranch(orgId, input),
      update: (arg1: string, arg2: any, arg3?: any): Promise<Branch> => {
        if (arg3 !== undefined) {
          return this.updateBranch(arg1, arg2, arg3);
        }
        return this.request<Branch>(`/branches/${arg1}`, {
          method: 'PATCH',
          body: JSON.stringify(arg2),
        });
      },
      updateStatus: (arg1: string, arg2: any, arg3?: any): Promise<Branch> => {
        if (arg3 !== undefined) {
          return this.updateBranchStatus(arg1, arg2, arg3);
        }
        const body = typeof arg2 === 'string' ? { operational_status: arg2 } : arg2;
        return this.request<Branch>(`/branches/${arg1}/status`, {
          method: 'PATCH',
          body: JSON.stringify(body),
        });
      },
    };
  }

  public get governance() {
    return {
      listAdministrators: (orgId: string, status?: string, scopeType?: string) => this.listAdministrators(orgId, status, scopeType),
      revokeAdministrator: (orgId: string, userId: string, ...rest: any[]) => {
        const reason = typeof rest[0] === 'string' && rest.length === 1 ? rest[0] : undefined;
        return this.revokeAdministrator(orgId, userId, reason);
      },
      listInvitations: (orgId: string, status?: string) => this.listInvitations(orgId, status),
      getInvitation: (orgId: string, id: string) => this.getInvitation(orgId, id),
      issueInvitation: (orgId: string, payload: InviteAdministratorRequest) => this.issueInvitation(orgId, payload),
      resendInvitation: (orgId: string, id: string, payload?: ResendInvitationRequest) => this.resendInvitation(orgId, id, payload),
      revokeInvitation: (orgId: string, id: string, payload?: RevokeInvitationRequest) => this.revokeInvitation(orgId, id, payload),
      getInvitationDetails: (token: string) => this.getInvitationDetails(token),
      acceptInvitation: (payload: AcceptInvitationRequest) => this.acceptInvitation(payload),
      setupInvitedPassword: (payload: SetupInvitedPasswordRequest) => this.setupInvitedPassword(payload),
      listOwners: (orgId: string) => this.listOwners(orgId),
      appointOwner: (orgId: string, payload: AppointOwnerRequest) => this.appointOwner(orgId, payload),
      removeOwner: (orgId: string, payload: RemoveOwnerRequest) => this.removeOwner(orgId, payload),
      setPrimaryRepresentative: (orgId: string, payload: SetPrimaryRepresentativeRequest) => this.setPrimaryRepresentative(orgId, payload),
      listTransfers: (orgId: string) => this.listTransfers(orgId),
      getTransfer: (orgId: string, id: string) => this.getTransfer(orgId, id),
      initiateTransfer: (orgId: string, payload: InitiateTransferRequest) => this.initiateTransfer(orgId, payload),
      reviewTransfer: (orgId: string, id: string, payload: ReviewTransferRequest) => this.reviewTransfer(orgId, id, payload),
      withdrawTransfer: (orgId: string, id: string) => this.withdrawTransfer(orgId, id),
      getPolicy: (orgId: string) => this.getGovernancePolicy(orgId),
      updatePolicy: (orgId: string, payload: UpdatePolicyRequest) => this.updateGovernancePolicy(orgId, payload),
      listHistory: (orgId: string, limit?: number, offset?: number) => this.listGovernanceHistory(orgId, limit, offset),
    };
  }

  public get onboarding() {
    return {
      registerApplicant: (payload: ApplicantRegistrationRequest) => this.registerApplicant(payload),
      verifyEmail: (payload: ApplicantEmailVerifyRequest) => this.verifyApplicantEmail(payload),
      listMyApplications: () => this.listMyApplications(),
      createDraft: (payload: ApplicationDraftCreateRequest) => this.createDraftApplication(payload),
      getApplication: (id: string) => this.getApplication(id),
      updateDraft: (id: string, payload: ApplicationDraftUpdateRequest) => this.updateDraftApplication(id, payload),
      uploadDocument: (id: string, payload: DocumentUploadRequest) => this.uploadDocument(id, payload),
      deleteDocument: (id: string, docId: string) => this.deleteDocument(id, docId),
      submit: (id: string, notes?: string) => this.submitApplication(id, notes),
      resubmit: (id: string, notes?: string) => this.resubmitApplication(id, notes),
      withdraw: (id: string, reason?: string) => this.withdrawApplication(id, reason),
    };
  }
}

// Canonical Aliases
export const ApiClient = UniteCareApiClient;
export type ApiClient = UniteCareApiClient;
