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
  NETWORK_FAILURE_MESSAGE,
  NetworkError,
  NotFoundError,
  RATE_LIMIT_MESSAGE,
  RateLimitError,
  SERVICE_UNAVAILABLE_MESSAGE,
  STRUCTURED_STORAGE_ERROR_CODES,
  ServiceUnavailableError,
  type StructuredStorageErrorCode,
  TimeoutError,
  UnauthorizedError,
  UpstreamChallengeError,
  ValidationError,
  containsUnsafeUpstreamContent,
} from './errors';

import type {
  AIGatewayStatusDTO,
  AcceptInvitationRequest,
  AcceptInvitationResponse,
  ActiveNeedsListResponse,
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
  ApprovalDetailResponse,
  ApprovalQueueListResponse,
  ApproveMembershipRequestPayload,
  ApprovedNeedsListResponse,
  AssessmentGroupDetail,
  AssessmentGroupDeleteResponse,
  AssessmentGroupListResponse,
  AssessmentGroupStatus,
  AssignmentCancelInput,
  AssignmentCompleteInput,
  AssignmentProgressUpdateInput,
  AssignmentReassignInput,
  AssistanceDeliveryDetailDTO,
  AssistanceDeliveryDTO,
  AvailabilityStatusResponse,
  AvailabilityUpdateInput,
  Branch,
  BranchCapabilities,
  BranchCreateInput,
  BranchListResponse,
  BranchOperationalStatus,
  BranchStatusUpdateInput,
  BranchUpdateInput,
  CategorySkillsCatalogResponse,
  CollaborationRequestInput,
  CollaborationReviewInput,
  CollaborationStatus,
  CollaborationUpdateInput,
  CorrectionRequestPayload,
  DeliveryCancelInput,
  DeliveryCreateInput,
  DeliveryDispatchInput,
  DeliveryEvidenceReviewInput,
  DeliveryEvidenceSummaryDTO,
  DeliveryEvidenceUploadInput,
  DeliveryListResponse,
  DeliveryReportInput,
  DeliveryReversalInput,
  DeliveryStatus,
  DeliveryVerifyInput,
  DocumentReplaceRequest,
  DocumentResponse,
  DocumentSignedUrlResponse,
  DocumentUploadRequest,
  EligibleOrganizationListResponse,
  FieldSubmissionCreateInput,
  FieldSubmissionDetail,
  FieldSubmissionListResponse,
  DuplicateReviewState,
  FieldSubmissionStatus,
  MatchingEngineStatusResponse,
  MatchingReconcileResponse,
  MultilingualTranslateRequest,
  MultilingualTranslateResponse,
  SimilarityDecisionState,
  SimilarityMatchItem,
  SubmissionCorrectionInput,
  SubmissionIntakeExtractInput,
  SubmissionIntakeExtractResponse,
  TranslationCapabilitiesResponse,
  FirstTimeNgoRegistrationRequest,
  GovernanceHistoryDTO,
  GovernancePolicyDTO,
  GroupSubmissionRelation,
  InitiateTransferRequest,
  ImpactAISummaryRequest,
  ImpactAISummaryResponse,
  IntegratedMembershipRequestCreate,
  InventoryAssistanceResponse,
  InventoryCatalogResponse,
  InventoryRecommendRequest,
  InvitationDTO,
  InvitationDetailsResponse,
  InviteAdministratorRequest,
  IssueInvitationResponse,
  MembershipRequestDTO,
  MembershipRequestListResponse,
  MyReporterNeedsListResponse,
  NeedAcceptInput,
  NeedApprovalDecision,
  NeedAuditLogListResponse,
  NeedCategory,
  NeedCollaborationDTO,
  NeedCreateInput,
  NeedDetailResponse,
  NeedDistributionMode,
  NeedDraftAiAssistRequest,
  NeedDraftAiAssistResponse,
  NeedDraftCreateInput,
  NeedDraftDetail,
  NeedDraftListResponse,
  NeedDraftUpdateInput,
  NeedIntakeAiExtractRequest,
  NeedIntakeAiExtractResponse,
  NeedEvidenceAttachmentSummary,
  NeedEvidenceUploadInput,
  NeedImpactSummaryResponse,
  NeedInquiryResponseInput,
  NeedPoolListResponse,
  NeedReleaseInput,
  NeedRequestAcceptInput,
  NeedRequestAcceptResponse,
  NeedRequestInquiryInput,
  NeedRequestInvalidInput,
  NeedRequestStatusFilter,
  NeedStatus,
  NeedUrgency,
  NeedVerificationInput,
  NeedVerificationStatus,
  ReporterSubmissionQueueResponse,
  NgoDashboardResponse,
  NgoNeedApprovalPolicyDTO,
  NgoNeedApprovalPolicyUpdateInput,
  OfficerCollaborationRequestCreateInput,
  OfficerCollaborationRequestDetail,
  OfficerCollaborationRequestListResponse,
  OfficerCollaborationRequestStatus,
  OfficerContextResponse,
  OfficerNeedRequestDetail,
  OfficerNeedRequestListResponse,
  OfficerOverviewResponse,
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
  OTPRequestPayload,
  OTPRequestResponse,
  OTPLoginRequest,
  OTPLoginResponse,
  OTPRegisterRequest,
  OTPRegisterResponse,
  PhoneChangeRequestPayload,
  PhoneChangeVerifyPayload,
  PhoneChangeResponse,
  LogoutAllResponse,
  RejectInvitationRequest,
  RejectMembershipRequestPayload,
  RemoveOwnerRequest,
  ResendInvitationRequest,
  ResendInvitationResponse,
  SubmissionAttachmentMetadata,
  SubmissionAttachmentUploadInput,
  SubmissionClinicalReviewInput,
  SubmissionContactLogCreateInput,
  SubmissionDuplicateReviewInput,
  SubmissionQueueScope,
  SubmissionUnderstandInput,
  SubmissionVerificationState,
  SubmissionVerificationUpdateInput,
  SubmissionWorkOrderApproveInput,
  RevokeInvitationRequest,
  ReviewApproveRequest,
  ReviewRejectRequest,
  ReviewTransferRequest,
  SessionMetadata,
  SetPrimaryRepresentativeRequest,
  SetupInvitedPasswordRequest,
  SetupInvitedPasswordResponse,
  BootstrapAdminRequest,
  BootstrapAdminResponse,
  BootstrapStatusResponse,
  MfaEnrollConfirmResponse,
  StorageHealthResponse,
  UpdatePolicyRequest,
  MemberSummaryDTO,
  MemberListResponse,
  MemberUpdateRequest,
  MemberAuditLogDTO,
  OrganizationAssignmentDetailResponse,
  OrganizationAssignmentListResponse,
  VolunteerInvitationCreateRequest,
  VolunteerInvitationDTO,
  GovernmentIDMetadataDTO,
  GovernmentIDReviewRequest,
  FieldSubmissionDTO,
  RecoveryAuthorizeRequest,
  RecoveryAuthorizeResponse,
  UserProfileDTO,
  VolunteerAssignmentStatus,
  VolunteerTaskAssignmentActionResponse,
  VolunteerTaskAssignmentCreateInput,
  VolunteerTaskAssignmentDTO,
  VolunteerTaskAssignmentListResponse,
  WorkerProfileUpdateInput,
  VolunteerApplicationStatus,
  BackgroundCheckStatus,
  EligibleVolunteerNgoDTO,
  VolunteerOnboardingConfigDTO,
  InlineSupportingDocumentInput,
  VolunteerApplicationCreateRequest,
  VolunteerApplicationUpdateRequest,
  VolunteerApplicationDocumentDTO,
  VolunteerApplicationSummaryDTO,
  VolunteerApplicationDetailDTO,
  VolunteerApplicationCreateResponse,
  VolunteerApplicationTrackResponse,
  VolunteerApplicationListResponse,
  VolunteerDashboardSummaryDTO,
  DirectRegisterVolunteerRequest,
  DirectRegisterVolunteerResponse,
  VolunteerInvitationPublicLookupDTO,
  VolunteerInvitationAcceptResponse,
} from './types';

export {
  ApiError,
  ConflictError,
  ForbiddenError,
  NetworkError,
  NotFoundError,
  RateLimitError,
  ServiceUnavailableError,
  TimeoutError,
  UnauthorizedError,
  UpstreamChallengeError,
  ValidationError,
};

export interface SafeApiDiagnosticLog {
  event:
    | 'api_upstream_challenge'
    | 'api_invalid_response'
    | 'api_server_error'
    | 'api_network_error'
    | 'api_timeout';
  code: string;
  method: string;
  path: string;
  status?: number;
  contentType?: string;
  cfRay?: string;
  timeoutMs?: number;
}

export interface ApiClientOptions {
  baseUrl?: string;
  bearerToken?: string | null;
  getBearerToken?: () => string | null | Promise<string | null>;
  getAuthToken?: () => string | null | Promise<string | null>;
  getCsrfToken?: () => string | null | Promise<string | null>;
  fetchFn?: typeof fetch;
  timeoutMs?: number;
  onDiagnostic?: (entry: SafeApiDiagnosticLog) => void;
}

export interface BinaryDocumentResponse {
  blob: Blob;
  contentType: string;
  fileName: string | null;
}

export type ApiClientConfig = ApiClientOptions;

const DEFAULT_TIMEOUT_MS = 30_000;

function sanitizePathForLog(rawUrl: string): string {
  try {
    const parsed = new URL(rawUrl, 'https://unitecare.local');
    return parsed.pathname;
  } catch {
    return rawUrl.split('?')[0].split('#')[0];
  }
}

function defaultDiagnosticLogger(entry: SafeApiDiagnosticLog): void {
  if (typeof console !== 'undefined' && typeof console.warn === 'function') {
    console.warn('[UniteCare API]', JSON.stringify(entry));
  }
}

function extractFilenameFromHeader(disposition: string | null): string | null {
  if (!disposition) return null;
  const utf8Match = disposition.match(/filename\*\s*=\s*UTF-8''([^;\r\n]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      // Fall through to quoted match
    }
  }
  const quotedMatch = disposition.match(/filename\s*=\s*"([^"]+)"/i);
  if (quotedMatch?.[1]) {
    return quotedMatch[1].trim();
  }
  const bareMatch = disposition.match(/filename\s*=\s*([^;\r\n]+)/i);
  if (bareMatch?.[1]) {
    return bareMatch[1].trim();
  }
  return null;
}

function isCloudflareOrHtmlChallenge(
  contentType: string,
  cfMitigated: string,
  bodyText: string
): boolean {
  if (cfMitigated.includes('challenge')) {
    return true;
  }
  const ct = contentType.toLowerCase();
  if (ct.includes('text/html') || ct.includes('application/xhtml')) {
    return true;
  }
  const trimmed = bodyText.trimStart();
  if (
    /^<!doctype\s+html/i.test(trimmed) ||
    /^<html[\s>]/i.test(trimmed) ||
    /just a moment/i.test(bodyText) ||
    /\/cdn-cgi\/challenge-platform/i.test(bodyText) ||
    /_cf_chl_opt/i.test(bodyText) ||
    /attention required!\s*\|\s*cloudflare/i.test(bodyText) ||
    /^\s*error code:\s*10\d{2}\s*$/i.test(bodyText)
  ) {
    return true;
  }
  return false;
}

function formatValidationDetail(detail: unknown): {
  message: string;
  items?: unknown[];
} {
  if (typeof detail === 'string') {
    return { message: detail };
  }
  if (Array.isArray(detail)) {
    const parts: string[] = [];
    for (const entry of detail) {
      if (entry && typeof entry === 'object') {
        const rec = entry as { loc?: unknown; msg?: unknown };
        const msg = typeof rec.msg === 'string' ? rec.msg.trim() : '';
        if (!msg) continue;
        let fieldLabel = '';
        if (Array.isArray(rec.loc)) {
          const fieldParts = rec.loc
            .filter((part) => typeof part === 'string' && part !== 'body' && part !== 'query')
            .map((part) => String(part).replace(/_/g, ' '));
          if (fieldParts.length > 0) {
            const rawField = fieldParts.join(' ');
            fieldLabel = rawField.charAt(0).toUpperCase() + rawField.slice(1);
          }
        }
        parts.push(fieldLabel ? `${fieldLabel}: ${msg}` : msg);
      } else if (typeof entry === 'string' && entry.trim()) {
        parts.push(entry.trim());
      }
    }
    return {
      message:
        parts.length > 0
          ? parts.join('; ')
          : 'Please check the entered information and try again.',
      items: detail,
    };
  }
  return { message: 'Please check the entered information and try again.' };
}

const SAFE_STRUCTURED_503_CODES = STRUCTURED_STORAGE_ERROR_CODES;

function extractSafeJsonDetail(raw: unknown): {
  detail?: string;
  errorCode?: string;
  validationItems?: unknown[];
} {
  if (typeof raw !== 'object' || raw === null) {
    return {};
  }
  const rawObj = raw as Record<string, unknown>;
  const errorCode =
    typeof rawObj.error_code === 'string' && rawObj.error_code.trim()
      ? rawObj.error_code.trim()
      : undefined;

  if (Array.isArray(rawObj.detail)) {
    const formatted = formatValidationDetail(rawObj.detail);
    return {
      detail: formatted.message,
      errorCode,
      validationItems: formatted.items,
    };
  }
  const candidate =
    typeof rawObj.detail === 'string'
      ? rawObj.detail.trim()
      : typeof rawObj.message === 'string'
        ? rawObj.message.trim()
        : '';

  if (!candidate || containsUnsafeUpstreamContent(candidate) || candidate.length > 500) {
    return { errorCode };
  }
  return { detail: candidate, errorCode };
}

export class ApiClient {
  private readonly baseUrl: string;
  private bearerToken: string | null = null;
  private readonly getAuthToken?: () => string | null | Promise<string | null>;
  private readonly getCsrfToken?: () => string | null | Promise<string | null>;
  private readonly fetch: typeof fetch;
  private readonly timeoutMs: number;
  private readonly onDiagnostic: (entry: SafeApiDiagnosticLog) => void;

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
    this.timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    this.onDiagnostic = options.onDiagnostic ?? defaultDiagnosticLogger;
  }

  public setBearerToken(token: string | null): void {
    this.bearerToken = token;
  }

  private buildUrl(
    path: string,
    params?: Record<string, string | number | boolean | undefined | null>
  ): string {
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
    return url;
  }

  private async applyAuthHeaders(
    headers: Record<string, string>,
    method: string
  ): Promise<void> {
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
  }

  private async executeFetch(
    url: string,
    init: RequestInit,
    externalSignal?: AbortSignal
  ): Promise<Response> {
    const controller =
      typeof AbortController !== 'undefined' ? new AbortController() : undefined;
    let timeoutId: ReturnType<typeof setTimeout> | undefined;
    let timedOut = false;

    const onExternalAbort = () => {
      controller?.abort();
    };
    if (externalSignal) {
      if (externalSignal.aborted) {
        controller?.abort();
      } else {
        externalSignal.addEventListener('abort', onExternalAbort, { once: true });
      }
    }

    if (controller && this.timeoutMs > 0) {
      timeoutId = setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, this.timeoutMs);
    }

    const method = (init.method || 'GET').toUpperCase();
    try {
      return await this.fetch(url, {
        ...init,
        credentials: 'include',
        signal: controller?.signal,
      });
    } catch (err: unknown) {
      if (timeoutId !== undefined) clearTimeout(timeoutId);
      const safePath = sanitizePathForLog(url);
      if (externalSignal?.aborted) {
        throw err;
      }
      if (timedOut || (err instanceof Error && err.name === 'AbortError')) {
        this.onDiagnostic({
          event: 'api_timeout',
          code: 'TIMEOUT',
          method,
          path: safePath,
          timeoutMs: this.timeoutMs,
        });
        throw new TimeoutError(SERVICE_UNAVAILABLE_MESSAGE, {
          kind: 'timeout',
          timeoutMs: this.timeoutMs,
        });
      }
      this.onDiagnostic({
        event: 'api_network_error',
        code: 'NETWORK_ERROR',
        method,
        path: safePath,
      });
      throw new NetworkError(NETWORK_FAILURE_MESSAGE, { kind: 'network_error' });
    } finally {
      if (timeoutId !== undefined) clearTimeout(timeoutId);
      if (externalSignal) {
        externalSignal.removeEventListener('abort', onExternalAbort);
      }
    }
  }

  private throwHttpError(
    response: Response,
    method: string,
    safePath: string,
    raw: unknown
  ): never {
    const contentType = response.headers.get('content-type') || '';
    const cfRay = response.headers.get('cf-ray') || undefined;
    const { detail: extractedDetail, errorCode: bodyErrorCode, validationItems } =
      extractSafeJsonDetail(raw);
    const headerErrorCode = response.headers.get('x-unitecare-error-code')?.trim() || undefined;
    const resolvedErrorCode = bodyErrorCode || headerErrorCode;

    if (response.status >= 500) {
      if (
        resolvedErrorCode &&
        SAFE_STRUCTURED_503_CODES.has(resolvedErrorCode) &&
        extractedDetail
      ) {
        this.onDiagnostic({
          event: 'api_server_error',
          code: resolvedErrorCode,
          method: method.toUpperCase(),
          path: safePath,
          status: response.status,
          contentType,
          cfRay,
        });
        throw new ServiceUnavailableError(
          response.status,
          extractedDetail,
          {
            kind: 'structured_service_unavailable',
            errorCode: resolvedErrorCode,
            status: response.status,
            cfRay,
          },
          resolvedErrorCode as StructuredStorageErrorCode
        );
      }

      this.onDiagnostic({
        event: 'api_server_error',
        code: 'SERVICE_UNAVAILABLE',
        method: method.toUpperCase(),
        path: safePath,
        status: response.status,
        contentType,
        cfRay,
      });
      throw new ServiceUnavailableError(response.status, SERVICE_UNAVAILABLE_MESSAGE, {
        kind: 'server_error',
        status: response.status,
        cfRay,
      });
    }

    switch (response.status) {
      case 401: {
        const msg = extractedDetail || 'Authentication required.';
        throw new UnauthorizedError(msg, msg, raw);
      }
      case 403: {
        const msg = extractedDetail || 'Access denied.';
        throw new ForbiddenError(msg, msg, raw, 'FORBIDDEN');
      }
      case 404: {
        const msg = extractedDetail || 'Resource not found.';
        throw new NotFoundError(msg, msg, raw);
      }
      case 409: {
        const msg = extractedDetail || 'Resource conflict.';
        throw new ConflictError(msg, msg, raw);
      }
      case 422:
      case 415:
      case 413:
      case 400: {
        const msg =
          extractedDetail || 'Please check the entered information and try again.';
        throw new ValidationError(
          msg,
          msg,
          validationItems,
          raw,
          response.status,
          resolvedErrorCode as any
        );
      }
      case 429: {
        const msg = extractedDetail || RATE_LIMIT_MESSAGE;
        throw new RateLimitError(msg, msg, raw);
      }
      default: {
        const msg = extractedDetail || SERVICE_UNAVAILABLE_MESSAGE;
        throw new ApiError(response.status, msg, msg, raw);
      }
    }
  }

  public async fetchBinary(
    path: string,
    options?: {
      params?: Record<string, string | number | boolean | undefined | null>;
      headers?: Record<string, string>;
      signal?: AbortSignal;
    }
  ): Promise<BinaryDocumentResponse> {
    const url = this.buildUrl(path, options?.params);
    const headers: Record<string, string> = {
      Accept: 'application/pdf,image/png,image/jpeg,application/octet-stream,*/*',
      ...(options?.headers ?? {}),
    };
    await this.applyAuthHeaders(headers, 'GET');

    const response = await this.executeFetch(
      url,
      { method: 'GET', headers },
      options?.signal
    );

    const contentType = response.headers.get('content-type') || '';
    const cfMitigated = (response.headers.get('cf-mitigated') || '').toLowerCase();
    const cfRay = response.headers.get('cf-ray') || undefined;
    const safePath = sanitizePathForLog(url);

    if (!response.ok) {
      let text = '';
      try {
        text = await response.text();
      } catch {
        text = '';
      }
      if (isCloudflareOrHtmlChallenge(contentType, cfMitigated, text)) {
        this.onDiagnostic({
          event: 'api_upstream_challenge',
          code: 'UPSTREAM_CHALLENGE',
          method: 'GET',
          path: safePath,
          status: response.status,
          contentType,
          cfRay,
        });
        throw new UpstreamChallengeError(response.status, SERVICE_UNAVAILABLE_MESSAGE, {
          kind: 'upstream_challenge',
          status: response.status,
          contentType,
          cfRay,
        });
      }
      let raw: unknown = null;
      const trimmed = text.trim();
      if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
        try {
          raw = JSON.parse(trimmed);
        } catch {
          raw = null;
        }
      }
      this.throwHttpError(response, 'GET', safePath, raw);
    }

    if (
      cfMitigated.includes('challenge') ||
      contentType.toLowerCase().includes('text/html') ||
      contentType.toLowerCase().includes('application/xhtml')
    ) {
      this.onDiagnostic({
        event: 'api_upstream_challenge',
        code: 'UPSTREAM_CHALLENGE',
        method: 'GET',
        path: safePath,
        status: response.status,
        contentType,
        cfRay,
      });
      throw new UpstreamChallengeError(response.status, SERVICE_UNAVAILABLE_MESSAGE, {
        kind: 'upstream_challenge',
        status: response.status,
        contentType,
        cfRay,
      });
    }

    const blob = await response.blob();
    if (!blob || blob.size === 0) {
      throw new ServiceUnavailableError(
        response.status,
        SERVICE_UNAVAILABLE_MESSAGE,
        { kind: 'unexpected_content_type', status: response.status, contentType, cfRay },
        'INVALID_RESPONSE'
      );
    }

    const normalizedType = (contentType.split(';')[0] || blob.type || 'application/octet-stream')
      .trim()
      .toLowerCase();
    const fileName = extractFilenameFromHeader(response.headers.get('content-disposition'));
    return { blob, contentType: normalizedType, fileName };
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

    const url = this.buildUrl(path, params);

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

    await this.applyAuthHeaders(headers, method);

    const response = await this.executeFetch(url, {
      method,
      headers,
      body: requestBody as BodyInit | null | undefined,
    });

    if (response.status === 204) {
      return undefined as unknown as T;
    }

    const contentType = response.headers.get('content-type') || '';
    const cfMitigated = (response.headers.get('cf-mitigated') || '').toLowerCase();
    const cfRay = response.headers.get('cf-ray') || undefined;
    const safePath = sanitizePathForLog(url);

    let text = '';
    try {
      text = await response.text();
    } catch {
      text = '';
    }

    // Detect Cloudflare managed challenge or unexpected HTML interstitials before JSON parsing
    if (isCloudflareOrHtmlChallenge(contentType, cfMitigated, text)) {
      this.onDiagnostic({
        event: 'api_upstream_challenge',
        code: 'UPSTREAM_CHALLENGE',
        method: method.toUpperCase(),
        path: safePath,
        status: response.status,
        contentType,
        cfRay,
      });
      throw new UpstreamChallengeError(response.status, SERVICE_UNAVAILABLE_MESSAGE, {
        kind: 'upstream_challenge',
        status: response.status,
        contentType,
        cfRay,
      });
    }

    const isJsonContentType =
      contentType.toLowerCase().includes('application/json') ||
      contentType.toLowerCase().includes('+json');
    const trimmedText = text.trim();

    let raw: unknown = null;
    let parsedJson = false;

    if (trimmedText.length > 0) {
      if (isJsonContentType) {
        try {
          raw = JSON.parse(trimmedText);
          parsedJson = true;
        } catch {
          this.onDiagnostic({
            event: 'api_invalid_response',
            code: 'INVALID_RESPONSE',
            method: method.toUpperCase(),
            path: safePath,
            status: response.status,
            contentType,
            cfRay,
          });
          throw new ServiceUnavailableError(
            response.status,
            SERVICE_UNAVAILABLE_MESSAGE,
            { kind: 'invalid_json', status: response.status, contentType, cfRay },
            'INVALID_RESPONSE'
          );
        }
      } else if (trimmedText.startsWith('{') || trimmedText.startsWith('[')) {
        try {
          raw = JSON.parse(trimmedText);
          parsedJson = true;
        } catch {
          parsedJson = false;
        }
      }

      if (!parsedJson) {
        this.onDiagnostic({
          event: 'api_invalid_response',
          code: 'INVALID_RESPONSE',
          method: method.toUpperCase(),
          path: safePath,
          status: response.status,
          contentType,
          cfRay,
        });
        throw new ServiceUnavailableError(
          response.status,
          SERVICE_UNAVAILABLE_MESSAGE,
          { kind: 'unexpected_content_type', status: response.status, contentType, cfRay },
          'INVALID_RESPONSE'
        );
      }
    }

    if (!response.ok) {
      this.throwHttpError(response, method, safePath, raw);
    }

    return (raw !== null ? raw : undefined) as T;
  }

  // ============================================================================
  // Community Needs & Multi-NGO Collaboration API
  // ============================================================================

  public readonly needs = {
    listPool: async (query?: {
      search?: string;
      category?: NeedCategory | string;
      urgency?: NeedUrgency | string;
      status?: NeedStatus | string;
      city?: string;
      available_only?: boolean;
      skip?: number;
      limit?: number;
    }): Promise<NeedPoolListResponse> => {
      return this.request<NeedPoolListResponse>('/needs/pool', 'GET', undefined, query);
    },

    listReporterSubmissions: async (query?: {
      verification_status?: NeedVerificationStatus | string;
      distribution_mode?: NeedDistributionMode | string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<ReporterSubmissionQueueResponse> => {
      return this.request<ReporterSubmissionQueueResponse>(
        '/needs/reporter-submissions',
        'GET',
        undefined,
        query
      );
    },

    listMySubmissions: async (): Promise<MyReporterNeedsListResponse> => {
      return this.request<MyReporterNeedsListResponse>('/needs/my-submissions');
    },

    listActive: async (query?: {
      status?: CollaborationStatus | string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<ActiveNeedsListResponse> => {
      return this.request<ActiveNeedsListResponse>('/needs/active', 'GET', undefined, query);
    },

    get: async (needId: string): Promise<NeedDetailResponse> => {
      return this.request<NeedDetailResponse>(`/needs/${needId}`);
    },

    create: async (payload: NeedCreateInput): Promise<NeedDetailResponse> => {
      return this.request<NeedDetailResponse>('/needs', 'POST', payload);
    },

    uploadEvidence: async (
      needId: string,
      payload: NeedEvidenceUploadInput
    ): Promise<NeedEvidenceAttachmentSummary> => {
      return this.request<NeedEvidenceAttachmentSummary>(
        `/needs/${needId}/attachments`,
        'POST',
        payload
      );
    },

    getEvidenceDownloadUrl: (needId: string, attachmentId: string): string => {
      return `${this.baseUrl}/needs/${needId}/attachments/${attachmentId}/download`;
    },

    verify: async (
      needId: string,
      payload: NeedVerificationInput
    ): Promise<NeedDetailResponse> => {
      return this.request<NeedDetailResponse>(`/needs/${needId}/verify`, 'POST', payload);
    },

    accept: async (
      needId: string,
      payload: NeedAcceptInput = {}
    ): Promise<NeedDetailResponse> => {
      return this.request<NeedDetailResponse>(`/needs/${needId}/accept`, 'POST', payload);
    },

    release: async (
      needId: string,
      payload: NeedReleaseInput
    ): Promise<NeedDetailResponse> => {
      return this.request<NeedDetailResponse>(`/needs/${needId}/release`, 'POST', payload);
    },

    respondToInquiry: async (
      needId: string,
      payload: NeedInquiryResponseInput
    ): Promise<NeedDetailResponse> => {
      return this.request<NeedDetailResponse>(
        `/needs/${needId}/inquiry-response`,
        'POST',
        payload
      );
    },

    listAudit: async (needId: string): Promise<NeedAuditLogListResponse> => {
      return this.request<NeedAuditLogListResponse>(`/needs/${needId}/audit`);
    },

    requestCollaboration: async (
      needId: string,
      payload: CollaborationRequestInput
    ): Promise<NeedCollaborationDTO> => {
      return this.request<NeedCollaborationDTO>(
        `/needs/${needId}/collaborations`,
        'POST',
        payload
      );
    },

    reviewCollaboration: async (
      needId: string,
      collaborationId: string,
      payload: CollaborationReviewInput
    ): Promise<NeedCollaborationDTO> => {
      return this.request<NeedCollaborationDTO>(
        `/needs/${needId}/collaborations/${collaborationId}/review`,
        'POST',
        payload
      );
    },

    updateCollaboration: async (
      needId: string,
      collaborationId: string,
      payload: CollaborationUpdateInput
    ): Promise<NeedCollaborationDTO> => {
      return this.request<NeedCollaborationDTO>(
        `/needs/${needId}/collaborations/${collaborationId}`,
        'PATCH',
        payload
      );
    },
  };

  // ============================================================================
  // WP7 Needs Officer Workspace API
  // ============================================================================

  public readonly needsOfficer = {
    getContext: async (): Promise<OfficerContextResponse> => {
      return this.request<OfficerContextResponse>('/needs-officer/context');
    },

    getCategoriesSkillsCatalog: async (): Promise<CategorySkillsCatalogResponse> => {
      return this.request<CategorySkillsCatalogResponse>(
        '/needs-officer/reference/categories-skills'
      );
    },

    getInventoryCatalog: async (query?: {
      category?: NeedCategory | string;
    }): Promise<InventoryCatalogResponse> => {
      return this.request<InventoryCatalogResponse>(
        '/needs-officer/reference/inventory-catalog',
        'GET',
        undefined,
        query
      );
    },

    recommendInventory: async (
      payload: InventoryRecommendRequest
    ): Promise<InventoryAssistanceResponse> => {
      return this.request<InventoryAssistanceResponse>(
        '/needs-officer/inventory/recommend',
        'POST',
        payload
      );
    },

    getTranslationLanguages: async (): Promise<TranslationCapabilitiesResponse> => {
      return this.request<TranslationCapabilitiesResponse>(
        '/needs-officer/reference/translation-languages'
      );
    },

    translateOperationalText: async (
      payload: MultilingualTranslateRequest
    ): Promise<MultilingualTranslateResponse> => {
      return this.request<MultilingualTranslateResponse>(
        '/needs-officer/translate',
        'POST',
        payload
      );
    },

    getOverview: async (query?: { branch_id?: string }): Promise<OfficerOverviewResponse> => {
      return this.request<OfficerOverviewResponse>(
        '/needs-officer/overview',
        'GET',
        undefined,
        query
      );
    },

    // Field Submissions
    listSubmissions: async (query?: {
      status?: FieldSubmissionStatus | string;
      queue_scope?: SubmissionQueueScope;
      urgency?: NeedUrgency | string;
      category?: NeedCategory | string;
      verification_state?: SubmissionVerificationState | string;
      duplicate_review_state?: DuplicateReviewState | string;
      sort_by?: 'triage_priority' | 'urgency' | 'submitted_at' | 'updated_at';
      branch_id?: string;
      date_from?: string;
      date_to?: string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<FieldSubmissionListResponse> => {
      return this.request<FieldSubmissionListResponse>(
        '/needs-officer/submissions',
        'GET',
        undefined,
        query
      );
    },

    createSubmission: async (
      payload: FieldSubmissionCreateInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        '/needs-officer/submissions',
        'POST',
        payload
      );
    },

    getSubmission: async (submissionId: string): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(`/needs-officer/submissions/${submissionId}`);
    },

    uploadAttachment: async (
      submissionId: string,
      payload: SubmissionAttachmentUploadInput
    ): Promise<SubmissionAttachmentMetadata> => {
      return this.request<SubmissionAttachmentMetadata>(
        `/needs-officer/submissions/${submissionId}/attachments`,
        'POST',
        payload
      );
    },

    getAttachmentDownloadUrl: (
      submissionId: string,
      attachmentId: string,
      inline = false
    ): string => {
      const qs = inline ? '?inline=true' : '';
      return `${this.baseUrl}/api/v1/needs-officer/submissions/${submissionId}/attachments/${attachmentId}/download${qs}`;
    },

    startSubmissionReview: async (
      submissionId: string,
      payload?: { review_notes?: string | null }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/start-review`,
        'POST',
        payload ?? {}
      );
    },

    requestClarification: async (
      submissionId: string,
      payload: { reason: string }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/request-clarification`,
        'POST',
        payload
      );
    },

    respondClarification: async (
      submissionId: string,
      payload: {
        response_notes: string;
        additional_notes?: string | null;
        affected_people_count?: number | null;
        affected_families_count?: number | null;
      }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/respond-clarification`,
        'POST',
        payload
      );
    },

    markDuplicate: async (
      submissionId: string,
      payload: { original_submission_id: string; reason: string }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/mark-duplicate`,
        'POST',
        payload
      );
    },

    rejectSubmission: async (
      submissionId: string,
      payload: { reason: string }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/reject`,
        'POST',
        payload
      );
    },

    linkSubmissionToNeed: async (
      submissionId: string,
      payload: { need_id: string; is_follow_up?: boolean; notes?: string | null }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/link-need`,
        'POST',
        payload
      );
    },

    updateSubmissionNotes: async (
      submissionId: string,
      payload: { review_notes: string }
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/notes`,
        'PATCH',
        payload
      );
    },

    updateSubmissionVerification: async (
      submissionId: string,
      payload: SubmissionVerificationUpdateInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/verification`,
        'POST',
        payload
      );
    },

    addSubmissionContactLog: async (
      submissionId: string,
      payload: SubmissionContactLogCreateInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/contact-logs`,
        'POST',
        payload
      );
    },

    updateSubmissionClinicalReview: async (
      submissionId: string,
      payload: SubmissionClinicalReviewInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/clinical-review`,
        'POST',
        payload
      );
    },

    reviewSubmissionDuplicates: async (
      submissionId: string,
      payload: SubmissionDuplicateReviewInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/duplicate-review`,
        'POST',
        payload
      );
    },

    approveSubmissionWorkOrder: async (
      submissionId: string,
      payload: SubmissionWorkOrderApproveInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/actions/approve-work-order`,
        'POST',
        payload
      );
    },

    understandSubmission: async (
      submissionId: string,
      payload: SubmissionUnderstandInput = {}
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/understand`,
        'POST',
        payload
      );
    },

    // Assessment Groups
    listGroups: async (query?: {
      status?: AssessmentGroupStatus | string;
      category?: NeedCategory | string;
      urgency?: NeedUrgency | string;
      sort_by?: 'priority' | 'updated_at' | 'report_count';
      branch_id?: string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<AssessmentGroupListResponse> => {
      return this.request<AssessmentGroupListResponse>(
        '/needs-officer/groups',
        'GET',
        undefined,
        query
      );
    },

    createGroup: async (payload: {
      title: string;
      locality?: string | null;
      branch_id?: string | null;
      notes?: string | null;
      submission_ids?: string[];
    }): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>('/needs-officer/groups', 'POST', payload);
    },

    getGroup: async (groupId: string): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(`/needs-officer/groups/${groupId}`);
    },

    updateGroup: async (
      groupId: string,
      payload: {
        title?: string | null;
        locality?: string | null;
        notes?: string | null;
        status?: AssessmentGroupStatus | null;
      }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}`,
        'PATCH',
        payload
      );
    },

    deleteGroup: async (
      groupId: string,
      reason?: string | null
    ): Promise<AssessmentGroupDeleteResponse> => {
      return this.request<AssessmentGroupDeleteResponse>(
        `/needs-officer/groups/${groupId}`,
        'DELETE',
        undefined,
        reason && reason.trim() ? { reason: reason.trim() } : undefined
      );
    },

    addSubmissionToGroup: async (
      groupId: string,
      payload: {
        submission_id: string;
        relation_type?: GroupSubmissionRelation;
        notes?: string | null;
      }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/submissions`,
        'POST',
        payload
      );
    },

    updateGroupSubmissionRelation: async (
      groupId: string,
      submissionId: string,
      payload: { relation_type: GroupSubmissionRelation; notes?: string | null }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/submissions/${submissionId}`,
        'PATCH',
        payload
      );
    },

    removeSubmissionFromGroup: async (
      groupId: string,
      submissionId: string
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/submissions/${submissionId}`,
        'DELETE'
      );
    },

    extractIntake: async (
      payload: SubmissionIntakeExtractInput
    ): Promise<SubmissionIntakeExtractResponse> => {
      return this.request<SubmissionIntakeExtractResponse>(
        '/needs-officer/intake/extract',
        'POST',
        payload
      );
    },

    correctSubmission: async (
      submissionId: string,
      payload: SubmissionCorrectionInput
    ): Promise<FieldSubmissionDetail> => {
      return this.request<FieldSubmissionDetail>(
        `/needs-officer/submissions/${submissionId}/correct`,
        'PATCH',
        payload
      );
    },

    finalizeGroup: async (
      groupId: string,
      payload?: { notes?: string | null }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/finalize`,
        'POST',
        payload ?? {}
      );
    },

    splitGroup: async (
      groupId: string,
      payload: {
        submission_ids: string[];
        new_group_title: string;
        new_group_locality?: string | null;
        notes?: string | null;
      }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/split`,
        'POST',
        payload
      );
    },

    mergeGroups: async (payload: {
      target_group_id: string;
      source_group_ids: string[];
      notes?: string | null;
    }): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        '/needs-officer/groups/merge',
        'POST',
        payload
      );
    },

    moveSubmissionBetweenGroups: async (
      groupId: string,
      payload: {
        submission_id: string;
        target_group_id: string;
        relation_type?: GroupSubmissionRelation;
        notes?: string | null;
      }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/move-submission`,
        'POST',
        payload
      );
    },

    generateDraftFromGroup: async (groupId: string): Promise<NeedDraftDetail> => {
      return this.request<NeedDraftDetail>(
        `/needs-officer/groups/${groupId}/generate-draft`,
        'POST'
      );
    },

    verifyAssessmentGroup: async (groupId: string): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/verify`,
        'POST'
      );
    },

    reviewAssessmentGroup: async (
      groupId: string,
      payload: { decision: 'confirmed' | 'rejected'; notes?: string | null }
    ): Promise<AssessmentGroupDetail> => {
      return this.request<AssessmentGroupDetail>(
        `/needs-officer/groups/${groupId}/review`,
        'POST',
        payload
      );
    },

    decideSimilarityMatch: async (
      matchId: string,
      payload: { decision: SimilarityDecisionState; notes?: string | null }
    ): Promise<SimilarityMatchItem> => {
      return this.request<SimilarityMatchItem>(
        `/needs-officer/matches/${matchId}/decision`,
        'POST',
        payload
      );
    },

    verifySimilarityMatch: async (matchId: string): Promise<SimilarityMatchItem> => {
      return this.request<SimilarityMatchItem>(
        `/needs-officer/matches/${matchId}/verify`,
        'POST'
      );
    },

    getMatchingStatus: async (branchId?: string): Promise<MatchingEngineStatusResponse> => {
      return this.request<MatchingEngineStatusResponse>(
        '/needs-officer/matching/status',
        'GET',
        undefined,
        branchId ? { branch_id: branchId } : undefined
      );
    },

    reconcileMatching: async (): Promise<MatchingReconcileResponse> => {
      return this.request<MatchingReconcileResponse>(
        '/needs-officer/matching/reconcile',
        'POST'
      );
    },

    // Need Drafts
    listDrafts: async (query?: {
      branch_id?: string;
      urgency?: NeedUrgency | string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<NeedDraftListResponse> => {
      return this.request<NeedDraftListResponse>(
        '/needs-officer/drafts',
        'GET',
        undefined,
        query
      );
    },

    createDraft: async (payload: NeedDraftCreateInput): Promise<NeedDraftDetail> => {
      return this.request<NeedDraftDetail>('/needs-officer/drafts', 'POST', payload);
    },

    getDraft: async (needId: string): Promise<NeedDraftDetail> => {
      return this.request<NeedDraftDetail>(`/needs-officer/drafts/${needId}`);
    },

    updateDraft: async (
      needId: string,
      payload: NeedDraftUpdateInput
    ): Promise<NeedDraftDetail> => {
      return this.request<NeedDraftDetail>(
        `/needs-officer/drafts/${needId}`,
        'PATCH',
        payload
      );
    },

    submitDraft: async (needId: string): Promise<NeedDraftDetail> => {
      return this.request<NeedDraftDetail>(`/needs-officer/drafts/${needId}/submit`, 'POST');
    },

    assistDraftWithAi: async (
      payload: NeedDraftAiAssistRequest
    ): Promise<NeedDraftAiAssistResponse> => {
      return this.request<NeedDraftAiAssistResponse>(
        '/needs-officer/drafts/assist',
        'POST',
        payload
      );
    },

    extractNeedIntakeWithAi: async (
      payload: NeedIntakeAiExtractRequest
    ): Promise<NeedIntakeAiExtractResponse> => {
      return this.request<NeedIntakeAiExtractResponse>(
        '/needs-officer/intake/ai-extract',
        'POST',
        payload
      );
    },

    // Approval Queue & Policy
    listApprovals: async (query?: {
      branch_id?: string;
      urgency?: NeedUrgency | string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<ApprovalQueueListResponse> => {
      return this.request<ApprovalQueueListResponse>(
        '/needs-officer/approvals',
        'GET',
        undefined,
        query
      );
    },

    getApproval: async (needId: string): Promise<ApprovalDetailResponse> => {
      return this.request<ApprovalDetailResponse>(`/needs-officer/approvals/${needId}`);
    },

    decideApproval: async (
      needId: string,
      payload: { decision: NeedApprovalDecision; reason?: string | null }
    ): Promise<ApprovalDetailResponse> => {
      return this.request<ApprovalDetailResponse>(
        `/needs-officer/approvals/${needId}/decision`,
        'POST',
        payload
      );
    },

    updateApprovalSensitivity: async (
      needId: string,
      payload: { is_sensitive_or_high_impact: boolean; reason?: string | null }
    ): Promise<ApprovalDetailResponse> => {
      return this.request<ApprovalDetailResponse>(
        `/needs-officer/approvals/${needId}/sensitivity`,
        'PATCH',
        payload
      );
    },

    getApprovalPolicy: async (): Promise<NgoNeedApprovalPolicyDTO> => {
      return this.request<NgoNeedApprovalPolicyDTO>('/needs-officer/policy');
    },

    updateApprovalPolicy: async (
      payload: NgoNeedApprovalPolicyUpdateInput
    ): Promise<NgoNeedApprovalPolicyDTO> => {
      return this.request<NgoNeedApprovalPolicyDTO>('/needs-officer/policy', 'PUT', payload);
    },

    // Approved Needs
    listApproved: async (query?: {
      branch_id?: string;
      urgency?: NeedUrgency | string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<ApprovedNeedsListResponse> => {
      return this.request<ApprovedNeedsListResponse>(
        '/needs-officer/approved',
        'GET',
        undefined,
        query
      );
    },

    applyFollowUpUpdate: async (
      needId: string,
      payload: {
        follow_up_submission_id: string;
        update_summary: string;
        updated_urgency?: NeedUrgency | null;
        updated_min_manpower?: number | null;
      }
    ): Promise<NeedDraftDetail> => {
      return this.request<NeedDraftDetail>(
        `/needs-officer/approved/${needId}/follow-up-update`,
        'POST',
        payload
      );
    },

    // Collaboration Requests
    listCollaborationRequests: async (query?: {
      status?: OfficerCollaborationRequestStatus | string;
      branch_id?: string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<OfficerCollaborationRequestListResponse> => {
      return this.request<OfficerCollaborationRequestListResponse>(
        '/needs-officer/collaborations',
        'GET',
        undefined,
        query
      );
    },

    createCollaborationRequest: async (
      payload: OfficerCollaborationRequestCreateInput
    ): Promise<OfficerCollaborationRequestDetail> => {
      return this.request<OfficerCollaborationRequestDetail>(
        '/needs-officer/collaborations',
        'POST',
        payload
      );
    },

    getCollaborationRequest: async (
      requestId: string
    ): Promise<OfficerCollaborationRequestDetail> => {
      return this.request<OfficerCollaborationRequestDetail>(
        `/needs-officer/collaborations/${requestId}`
      );
    },

    publishCollaborationRequest: async (
      requestId: string
    ): Promise<OfficerCollaborationRequestDetail> => {
      return this.request<OfficerCollaborationRequestDetail>(
        `/needs-officer/collaborations/${requestId}/publish`,
        'POST'
      );
    },

    reviewCollaborationResponse: async (
      requestId: string,
      collaborationId: string,
      payload: CollaborationReviewInput
    ): Promise<OfficerCollaborationRequestDetail> => {
      return this.request<OfficerCollaborationRequestDetail>(
        `/needs-officer/collaborations/${requestId}/responses/${collaborationId}/review`,
        'POST',
        payload
      );
    },

    completeCollaborationRequest: async (
      requestId: string,
      payload?: { completion_notes?: string | null }
    ): Promise<OfficerCollaborationRequestDetail> => {
      return this.request<OfficerCollaborationRequestDetail>(
        `/needs-officer/collaborations/${requestId}/complete`,
        'POST',
        payload ?? {}
      );
    },

    raiseCollaborationIssue: async (
      requestId: string,
      payload: { reason: string }
    ): Promise<OfficerCollaborationRequestDetail> => {
      return this.request<OfficerCollaborationRequestDetail>(
        `/needs-officer/collaborations/${requestId}/raise-issue`,
        'POST',
        payload
      );
    },

    // Need Requests (Independent Field Reporter Intake Queue)
    listRequests: async (query?: {
      status?: NeedRequestStatusFilter | string;
      urgency?: NeedUrgency | string;
      category?: NeedCategory | string;
      distribution_mode?: NeedDistributionMode | string;
      search?: string;
      skip?: number;
      limit?: number;
    }): Promise<OfficerNeedRequestListResponse> => {
      return this.request<OfficerNeedRequestListResponse>(
        '/needs-officer/requests',
        'GET',
        undefined,
        query
      );
    },

    getRequest: async (needId: string): Promise<OfficerNeedRequestDetail> => {
      return this.request<OfficerNeedRequestDetail>(`/needs-officer/requests/${needId}`);
    },

    acceptRequest: async (
      needId: string,
      payload: NeedRequestAcceptInput = {}
    ): Promise<NeedRequestAcceptResponse> => {
      return this.request<NeedRequestAcceptResponse>(
        `/needs-officer/requests/${needId}/accept`,
        'POST',
        payload
      );
    },

    inquireRequest: async (
      needId: string,
      payload: NeedRequestInquiryInput
    ): Promise<OfficerNeedRequestDetail> => {
      return this.request<OfficerNeedRequestDetail>(
        `/needs-officer/requests/${needId}/inquire`,
        'POST',
        payload
      );
    },

    markRequestInvalid: async (
      needId: string,
      payload: NeedRequestInvalidInput
    ): Promise<OfficerNeedRequestDetail> => {
      return this.request<OfficerNeedRequestDetail>(
        `/needs-officer/requests/${needId}/invalid`,
        'POST',
        payload
      );
    },
  };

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

    getDashboard: async (organizationId: string): Promise<NgoDashboardResponse> => {
      return this.request<NgoDashboardResponse>(`/organizations/${organizationId}/dashboard`);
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

    requestOtp: async (payload: OTPRequestPayload): Promise<OTPRequestResponse> => {
      return this.request<OTPRequestResponse>('/auth/otp/request', 'POST', {
        phone: payload.phone,
        purpose: payload.purpose ?? 'login',
        ...(payload.request_source_fingerprint
          ? { request_source_fingerprint: payload.request_source_fingerprint }
          : {}),
      });
    },

    loginWithOtp: async (payload: OTPLoginRequest): Promise<OTPLoginResponse> => {
      return this.request<OTPLoginResponse>('/auth/otp/login', 'POST', {
        challenge_id: payload.challenge_id,
        otp_code: payload.otp_code,
        ...(payload.active_scope_type ? { active_scope_type: payload.active_scope_type } : {}),
        ...(payload.active_scope_id ? { active_scope_id: payload.active_scope_id } : {}),
        ...(payload.active_jurisdiction_code
          ? { active_jurisdiction_code: payload.active_jurisdiction_code }
          : {}),
        client_type: payload.client_type ?? 'web',
      });
    },

    registerWithOtp: async (payload: OTPRegisterRequest): Promise<OTPRegisterResponse> => {
      return this.request<OTPRegisterResponse>('/auth/otp/register', 'POST', {
        challenge_id: payload.challenge_id,
        otp_code: payload.otp_code,
        role_code: payload.role_code,
        scope_type: payload.scope_type ?? 'platform',
        ...(payload.scope_id ? { scope_id: payload.scope_id } : {}),
        ...(payload.jurisdiction_code ? { jurisdiction_code: payload.jurisdiction_code } : {}),
      });
    },

    requestPhoneChange: async (
      payload: PhoneChangeRequestPayload
    ): Promise<OTPRequestResponse> => {
      return this.request<OTPRequestResponse>('/auth/otp/phone-change/request', 'POST', {
        new_phone: payload.new_phone,
      });
    },

    verifyPhoneChange: async (
      payload: PhoneChangeVerifyPayload
    ): Promise<PhoneChangeResponse> => {
      return this.request<PhoneChangeResponse>('/auth/otp/phone-change/verify', 'POST', {
        challenge_id: payload.challenge_id,
        otp_code: payload.otp_code,
      });
    },

    logout: async (): Promise<{ status?: string; success?: boolean; message: string }> => {
      return this.request<{ status?: string; success?: boolean; message: string }>('/auth/logout', 'POST');
    },

    logoutAll: async (): Promise<LogoutAllResponse> => {
      return this.request<LogoutAllResponse>('/auth/logout-all', 'POST');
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

    getBootstrapStatus: async (): Promise<BootstrapStatusResponse> => {
      return this.request<BootstrapStatusResponse>('/auth/bootstrap/status');
    },

    bootstrapPlatformAdmin: async (payload: BootstrapAdminRequest): Promise<BootstrapAdminResponse> => {
      return this.request<BootstrapAdminResponse>('/auth/bootstrap', 'POST', payload);
    },

    confirmMfaEnrollment: async (payload: {
      enrollment_token: string;
      totp_code: string;
    }): Promise<MfaEnrollConfirmResponse> => {
      return this.request<MfaEnrollConfirmResponse>('/auth/mfa/enroll/confirm', 'POST', payload);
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
        fullName: a.fullName ?? a.full_name ?? null,
        full_name: a.full_name ?? a.fullName ?? null,
        name: a.full_name ?? a.fullName ?? a.name ?? a.email,
        status: a.status ?? 'active',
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
        recipientName: i.recipientName ?? i.recipient_name ?? null,
        recipient_name: i.recipient_name ?? i.recipientName ?? null,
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
        rejectedAt: i.rejectedAt ?? i.rejected_at ?? null,
        rejected_at: i.rejected_at ?? i.rejectedAt ?? null,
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

    listMembershipRequests: async (
      organizationId: string,
      status?: string
    ): Promise<MembershipRequestDTO[]> => {
      const query = status ? `?status=${encodeURIComponent(status)}` : '';
      const raw = await this.request<MembershipRequestListResponse | MembershipRequestDTO[]>(
        `/organizations/${organizationId}/membership-requests${query}`
      );
      if (Array.isArray(raw)) {
        return raw;
      }
      return Array.isArray(raw?.items) ? raw.items : [];
    },

    approveMembershipRequest: (
      organizationId: string,
      requestId: string,
      payload?: ApproveMembershipRequestPayload
    ): Promise<MembershipRequestDTO> => {
      return this.request<MembershipRequestDTO>(
        `/organizations/${organizationId}/membership-requests/${requestId}/approve`,
        'POST',
        payload || {}
      );
    },

    rejectMembershipRequest: (
      organizationId: string,
      requestId: string,
      payload: RejectMembershipRequestPayload
    ): Promise<MembershipRequestDTO> => {
      return this.request<MembershipRequestDTO>(
        `/organizations/${organizationId}/membership-requests/${requestId}/reject`,
        'POST',
        payload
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

    reject: (payloadOrToken: RejectInvitationRequest | string): Promise<InvitationDTO> => {
      const body = typeof payloadOrToken === 'string' ? { token: payloadOrToken } : payloadOrToken;
      return this.request<InvitationDTO>(
        '/invitations/reject',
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
    listEligibleOrganizations: (params?: {
      search?: string;
      category?: string;
      skip?: number;
      limit?: number;
    }): Promise<EligibleOrganizationListResponse> => {
      return this.listEligibleOrganizations(params);
    },

    submitMembershipRequest: (
      payload: IntegratedMembershipRequestCreate
    ): Promise<MembershipRequestDTO> => {
      return this.submitMembershipRequest(payload);
    },

    listMyMembershipRequests: (): Promise<MembershipRequestListResponse> => {
      return this.listMyMembershipRequests();
    },

    registerNgo: (payload: FirstTimeNgoRegistrationRequest): Promise<ApplicationDetail> => {
      return this.registerNgo(payload);
    },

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

    getAdminDocumentDownloadUrl: (applicationId: string, documentId: string): string => {
      return this.getAdminDocumentDownloadUrl(applicationId, documentId);
    },

    getAdminDocumentPreviewUrl: (applicationId: string, documentId: string): string => {
      return this.getAdminDocumentPreviewUrl(applicationId, documentId);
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

  async listEligibleOrganizations(params?: {
    search?: string;
    category?: string;
    skip?: number;
    limit?: number;
  }): Promise<EligibleOrganizationListResponse> {
    return this.request<EligibleOrganizationListResponse>(
      '/onboarding/organizations',
      'GET',
      undefined,
      params
    );
  }

  async submitMembershipRequest(
    payload: IntegratedMembershipRequestCreate
  ): Promise<MembershipRequestDTO> {
    return this.request<MembershipRequestDTO>(
      '/onboarding/membership-requests',
      'POST',
      payload
    );
  }

  async listMyMembershipRequests(): Promise<MembershipRequestListResponse> {
    return this.request<MembershipRequestListResponse>(
      '/onboarding/membership-requests/mine',
      'GET'
    );
  }

  async registerNgo(payload: FirstTimeNgoRegistrationRequest): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>('/onboarding/register-ngo', 'POST', payload);
  }

  async verifyApplicantEmail(payload: ApplicantEmailVerifyRequest): Promise<ApplicantEmailVerifyResponse> {
    return this.request<ApplicantEmailVerifyResponse>('/onboarding/verify-email', 'POST', payload);
  }

  async listMyApplications(): Promise<OnboardingApplicationSummary[]> {
    return this.request<OnboardingApplicationSummary[]>('/onboarding/applications/mine', 'GET');
  }

  async getMyNgoDashboard(organizationId?: string): Promise<NgoDashboardResponse> {
    return this.request<NgoDashboardResponse>(
      '/onboarding/dashboard',
      'GET',
      undefined,
      organizationId ? { organization_id: organizationId } : undefined
    );
  }

  async getOrganizationDashboard(organizationId: string): Promise<NgoDashboardResponse> {
    return this.organizations.getDashboard(organizationId);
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

  async replaceDocument(
    applicationId: string,
    documentId: string,
    payload: DocumentReplaceRequest
  ): Promise<DocumentResponse> {
    return this.request<DocumentResponse>(
      `/onboarding/applications/${applicationId}/documents/${documentId}`,
      'PUT',
      payload
    );
  }

  async getDocumentSignedUrl(
    applicationId: string,
    documentId: string,
    expiresIn?: number
  ): Promise<DocumentSignedUrlResponse> {
    return this.request<DocumentSignedUrlResponse>(
      `/onboarding/applications/${applicationId}/documents/${documentId}/signed-url`,
      'GET',
      undefined,
      expiresIn ? { expires_in: expiresIn } : undefined
    );
  }

  async deleteDocument(applicationId: string, documentId: string): Promise<void> {
    return this.request<void>(`/onboarding/applications/${applicationId}/documents/${documentId}`, 'DELETE');
  }

  getDocumentDownloadUrl(applicationId: string, documentId: string): string {
    const cleanBase = this.baseUrl.replace(/\/+$/, '');
    const prefix = cleanBase.endsWith('/api/v1') ? '' : '/api/v1';
    return `${cleanBase}${prefix}/onboarding/applications/${applicationId}/documents/${documentId}/download`;
  }

  getAdminDocumentDownloadUrl(applicationId: string, documentId: string): string {
    const cleanBase = this.baseUrl.replace(/\/+$/, '');
    const prefix = cleanBase.endsWith('/api/v1') ? '' : '/api/v1';
    return `${cleanBase}${prefix}/onboarding/admin/applications/${applicationId}/documents/${documentId}/download`;
  }

  getAdminDocumentPreviewUrl(applicationId: string, documentId: string): string {
    const cleanBase = this.baseUrl.replace(/\/+$/, '');
    const prefix = cleanBase.endsWith('/api/v1') ? '' : '/api/v1';
    return `${cleanBase}${prefix}/onboarding/admin/applications/${applicationId}/documents/${documentId}/preview`;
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

  async startApplicationReview(applicationId: string): Promise<ApplicationDetail> {
    return this.request<ApplicationDetail>(
      `/onboarding/admin/applications/${applicationId}/start-review`,
      'POST'
    );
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

  async getBootstrapStatus(): Promise<BootstrapStatusResponse> {
    return this.auth.getBootstrapStatus();
  }

  async bootstrapPlatformAdmin(payload: BootstrapAdminRequest): Promise<BootstrapAdminResponse> {
    return this.auth.bootstrapPlatformAdmin(payload);
  }

  async confirmMfaEnrollment(payload: {
    enrollment_token: string;
    totp_code: string;
  }): Promise<MfaEnrollConfirmResponse> {
    return this.auth.confirmMfaEnrollment(payload);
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

  async rejectInvitation(payloadOrToken: RejectInvitationRequest | string): Promise<InvitationDTO> {
    return this.invitations.reject(payloadOrToken);
  }

  async listMembershipRequests(
    organizationId: string,
    status?: string
  ): Promise<MembershipRequestDTO[]> {
    return this.governance.listMembershipRequests(organizationId, status);
  }

  async approveMembershipRequest(
    organizationId: string,
    requestId: string,
    payload?: ApproveMembershipRequestPayload
  ): Promise<MembershipRequestDTO> {
    return this.governance.approveMembershipRequest(organizationId, requestId, payload);
  }

  async rejectMembershipRequest(
    organizationId: string,
    requestId: string,
    payload: RejectMembershipRequestPayload
  ): Promise<MembershipRequestDTO> {
    return this.governance.rejectMembershipRequest(organizationId, requestId, payload);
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

  async getAdminStorageHealth(): Promise<StorageHealthResponse> {
    return this.request<StorageHealthResponse>('/onboarding/admin/storage/health');
  }

  // =========================================================================
  // Members, Volunteer Invitations, Government ID KYC & Submissions
  // =========================================================================

  readonly members = {
    list: (
      organizationId: string,
      params?: {
        search?: string;
        status?: string;
        role_code?: string;
        branch_id?: string;
        page?: number;
        page_size?: number;
      }
    ): Promise<MemberListResponse> => {
      const qs = new URLSearchParams();
      if (params?.search) qs.set('search', params.search);
      if (params?.status && params.status !== 'all') qs.set('status', params.status);
      if (params?.role_code && params.role_code !== 'all') qs.set('role_code', params.role_code);
      if (params?.branch_id && params.branch_id !== 'all') qs.set('branch_id', params.branch_id);
      if (params?.page) qs.set('page', String(params.page));
      if (params?.page_size) qs.set('page_size', String(params.page_size));
      const suffix = qs.toString() ? `?${qs.toString()}` : '';
      return this.request<MemberListResponse>(`/organizations/${organizationId}/members${suffix}`);
    },

    get: (organizationId: string, membershipId: string): Promise<MemberSummaryDTO> => {
      return this.request<MemberSummaryDTO>(
        `/organizations/${organizationId}/members/${membershipId}`
      );
    },

    update: (
      organizationId: string,
      membershipId: string,
      payload: MemberUpdateRequest
    ): Promise<MemberSummaryDTO> => {
      return this.request<MemberSummaryDTO>(
        `/organizations/${organizationId}/members/${membershipId}`,
        'PATCH',
        payload
      );
    },

    listAuditLogs: (
      organizationId: string,
      membershipId: string
    ): Promise<MemberAuditLogDTO[]> => {
      return this.request<MemberAuditLogDTO[]>(
        `/organizations/${organizationId}/members/${membershipId}/audit`
      );
    },

    createVolunteerInvitation: (
      organizationId: string,
      payload: VolunteerInvitationCreateRequest
    ): Promise<VolunteerInvitationDTO> => {
      return this.request<VolunteerInvitationDTO>(
        `/organizations/${organizationId}/volunteer-invitations`,
        'POST',
        payload
      );
    },

    listVolunteerInvitations: (
      organizationId: string,
      params?: { status?: string; branch_id?: string }
    ): Promise<VolunteerInvitationDTO[]> => {
      const qs = new URLSearchParams();
      if (params?.status && params.status !== 'all') qs.set('status', params.status);
      if (params?.branch_id && params.branch_id !== 'all') qs.set('branch_id', params.branch_id);
      const suffix = qs.toString() ? `?${qs.toString()}` : '';
      return this.request<VolunteerInvitationDTO[]>(
        `/organizations/${organizationId}/volunteer-invitations${suffix}`
      );
    },

    resendVolunteerInvitation: (
      organizationId: string,
      invitationId: string
    ): Promise<VolunteerInvitationDTO> => {
      return this.request<VolunteerInvitationDTO>(
        `/organizations/${organizationId}/volunteer-invitations/${invitationId}/resend`,
        'POST',
        {}
      );
    },

    revokeVolunteerInvitation: (
      organizationId: string,
      invitationId: string
    ): Promise<VolunteerInvitationDTO> => {
      return this.request<VolunteerInvitationDTO>(
        `/organizations/${organizationId}/volunteer-invitations/${invitationId}/revoke`,
        'POST',
        {}
      );
    },

    requestMembershipCorrection: (
      organizationId: string,
      requestId: string,
      correctionNotes: string
    ): Promise<{ id: string; status: string; correction_notes: string }> => {
      return this.request<{ id: string; status: string; correction_notes: string }>(
        `/organizations/${organizationId}/membership-requests/${requestId}/request-correction`,
        'POST',
        { correction_notes: correctionNotes }
      );
    },

    getMemberGovernmentId: (
      organizationId: string,
      userId: string
    ): Promise<GovernmentIDMetadataDTO> => {
      return this.request<GovernmentIDMetadataDTO>(
        `/organizations/${organizationId}/members/${userId}/government-id`
      );
    },

    reviewMemberGovernmentId: (
      organizationId: string,
      userId: string,
      documentId: string,
      payload: GovernmentIDReviewRequest
    ): Promise<GovernmentIDMetadataDTO> => {
      return this.request<GovernmentIDMetadataDTO>(
        `/organizations/${organizationId}/members/${userId}/government-id/${documentId}/review`,
        'POST',
        payload
      );
    },

    listOrganizationSubmissions: (
      organizationId: string
    ): Promise<FieldSubmissionDTO[]> => {
      return this.request<FieldSubmissionDTO[]>(
        `/organizations/${organizationId}/submissions`
      );
    },

    reviewSubmission: (
      organizationId: string,
      submissionId: string,
      payload: { status: string; review_notes?: string }
    ): Promise<FieldSubmissionDTO> => {
      return this.request<FieldSubmissionDTO>(
        `/organizations/${organizationId}/submissions/${submissionId}/review`,
        'POST',
        payload
      );
    },

    authorizeRecovery: (
      payload: RecoveryAuthorizeRequest
    ): Promise<RecoveryAuthorizeResponse> => {
      return this.request<RecoveryAuthorizeResponse>(
        '/auth/otp/recovery/authorize',
        'POST',
        payload
      );
    },

    getMyProfile: (): Promise<UserProfileDTO> => {
      return this.request<UserProfileDTO>('/me/profile');
    },

    updateMyProfile: (payload: WorkerProfileUpdateInput): Promise<UserProfileDTO> => {
      return this.request<UserProfileDTO>('/me/profile', 'PATCH', payload);
    },

    getMyAvailability: (): Promise<AvailabilityStatusResponse> => {
      return this.request<AvailabilityStatusResponse>('/me/availability');
    },

    updateMyAvailability: (
      payload: AvailabilityUpdateInput
    ): Promise<AvailabilityStatusResponse> => {
      return this.request<AvailabilityStatusResponse>('/me/availability', 'PATCH', payload);
    },

    listMyVolunteerAssignments: (
      statusFilter?: string
    ): Promise<VolunteerTaskAssignmentListResponse> => {
      const qs =
        statusFilter && statusFilter !== 'all'
          ? `?status=${encodeURIComponent(statusFilter)}`
          : '';
      return this.request<VolunteerTaskAssignmentListResponse>(
        `/me/volunteer-assignments${qs}`
      );
    },

    getMyVolunteerAssignment: (
      assignmentId: string
    ): Promise<VolunteerTaskAssignmentDTO> => {
      return this.request<VolunteerTaskAssignmentDTO>(
        `/me/volunteer-assignments/${assignmentId}`
      );
    },

    acceptMyAssignment: (
      assignmentId: string
    ): Promise<VolunteerTaskAssignmentActionResponse> => {
      return this.request<VolunteerTaskAssignmentActionResponse>(
        `/me/volunteer-assignments/${assignmentId}/accept`,
        'POST'
      );
    },

    declineMyAssignment: (
      assignmentId: string,
      reason?: string | null
    ): Promise<VolunteerTaskAssignmentActionResponse> => {
      return this.request<VolunteerTaskAssignmentActionResponse>(
        `/me/volunteer-assignments/${assignmentId}/decline`,
        'POST',
        { reason: reason ?? null }
      );
    },

    updateMyAssignmentProgress: (
      assignmentId: string,
      payload: AssignmentProgressUpdateInput
    ): Promise<VolunteerTaskAssignmentActionResponse> => {
      return this.request<VolunteerTaskAssignmentActionResponse>(
        `/me/volunteer-assignments/${assignmentId}/progress`,
        'PATCH',
        payload
      );
    },

    completeMyAssignment: (
      assignmentId: string,
      payload: AssignmentCompleteInput
    ): Promise<VolunteerTaskAssignmentActionResponse> => {
      return this.request<VolunteerTaskAssignmentActionResponse>(
        `/me/volunteer-assignments/${assignmentId}/complete`,
        'POST',
        payload
      );
    },

    createOrganizationAssignment: (
      organizationId: string,
      payload: VolunteerTaskAssignmentCreateInput
    ): Promise<VolunteerTaskAssignmentDTO> => {
      return this.request<VolunteerTaskAssignmentDTO>(
        `/organizations/${organizationId}/assignments`,
        'POST',
        payload
      );
    },

    listOrganizationAssignments: (
      organizationId: string,
      params?: {
        need_id?: string;
        collaboration_id?: string;
        branch_id?: string;
        assigned_user_id?: string;
        status?: VolunteerAssignmentStatus | string;
      }
    ): Promise<OrganizationAssignmentListResponse> => {
      const sp = new URLSearchParams();
      if (params?.need_id) sp.set('need_id', params.need_id);
      if (params?.collaboration_id) sp.set('collaboration_id', params.collaboration_id);
      if (params?.branch_id) sp.set('branch_id', params.branch_id);
      if (params?.assigned_user_id) sp.set('assigned_user_id', params.assigned_user_id);
      if (params?.status && params.status !== 'all') sp.set('status', params.status);
      const qs = sp.toString() ? `?${sp.toString()}` : '';
      return this.request<OrganizationAssignmentListResponse>(
        `/organizations/${organizationId}/assignments${qs}`
      );
    },

    getOrganizationAssignment: (
      organizationId: string,
      assignmentId: string
    ): Promise<OrganizationAssignmentDetailResponse> => {
      return this.request<OrganizationAssignmentDetailResponse>(
        `/organizations/${organizationId}/assignments/${assignmentId}`
      );
    },

    cancelOrganizationAssignment: (
      organizationId: string,
      assignmentId: string,
      payload: AssignmentCancelInput
    ): Promise<VolunteerTaskAssignmentDTO> => {
      return this.request<VolunteerTaskAssignmentDTO>(
        `/organizations/${organizationId}/assignments/${assignmentId}/cancel`,
        'POST',
        payload
      );
    },

    reassignOrganizationAssignment: (
      organizationId: string,
      assignmentId: string,
      payload: AssignmentReassignInput
    ): Promise<VolunteerTaskAssignmentDTO> => {
      return this.request<VolunteerTaskAssignmentDTO>(
        `/organizations/${organizationId}/assignments/${assignmentId}/reassign`,
        'POST',
        payload
      );
    },

    listMyInvitations: (): Promise<VolunteerInvitationDTO[]> => {
      return this.request<VolunteerInvitationDTO[]>('/me/invitations');
    },

    redeemMyInvitation: (inviteCode: string): Promise<MemberSummaryDTO> => {
      return this.request<MemberSummaryDTO>('/me/invitations/redeem', 'POST', {
        invite_code: inviteCode,
      });
    },

    getMemberGovIdFileUrl: (
      organizationId: string,
      userId: string,
      documentId: string,
      side: 'front' | 'back',
      download = false
    ): string => {
      const qs = download ? '?download=true' : '';
      return this.buildUrl(
        `/organizations/${organizationId}/members/${userId}/government-id/${documentId}/file/${side}${qs}`
      );
    },

    fetchMemberGovIdFile: (
      organizationId: string,
      userId: string,
      documentId: string,
      side: 'front' | 'back',
      options?: { download?: boolean; signal?: AbortSignal }
    ): Promise<BinaryDocumentResponse> => {
      return this.fetchBinary(
        `/organizations/${organizationId}/members/${userId}/government-id/${documentId}/file/${side}`,
        {
          params: options?.download ? { download: true } : undefined,
          signal: options?.signal,
        }
      );
    },
  };

  // ============================================================================
  // Complete Volunteer Onboarding, Applications, Direct Registration & Invitations
  // ============================================================================

  public readonly volunteers = {
    getConfig: (): Promise<VolunteerOnboardingConfigDTO> => {
      return this.request<VolunteerOnboardingConfigDTO>('/volunteers/config');
    },

    listEligibleNgos: (params?: {
      search?: string;
      limit?: number;
    }): Promise<EligibleVolunteerNgoDTO[]> => {
      const qs = new URLSearchParams();
      if (params?.search) qs.set('search', params.search);
      if (params?.limit) qs.set('limit', String(params.limit));
      const suffix = qs.toString() ? `?${qs.toString()}` : '';
      return this.request<EligibleVolunteerNgoDTO[]>(
        `/volunteers/eligible-ngos${suffix}`
      );
    },

    createApplication: (
      payload: VolunteerApplicationCreateRequest,
      idempotencyKey?: string
    ): Promise<VolunteerApplicationCreateResponse> => {
      return this.request<VolunteerApplicationCreateResponse>(
        '/volunteers/applications',
        {
          method: 'POST',
          body: JSON.stringify(payload),
          headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
        }
      );
    },

    trackApplication: (payload: {
      application_code: string;
      primary_phone: string;
    }): Promise<VolunteerApplicationTrackResponse> => {
      return this.request<VolunteerApplicationTrackResponse>(
        '/volunteers/applications/track',
        'POST',
        payload
      );
    },

    listMyApplications: (): Promise<VolunteerApplicationSummaryDTO[]> => {
      return this.request<VolunteerApplicationSummaryDTO[]>(
        '/volunteers/applications/mine'
      );
    },

    getApplication: (
      applicationId: string,
      trackingToken?: string
    ): Promise<VolunteerApplicationDetailDTO> => {
      return this.request<VolunteerApplicationDetailDTO>(
        `/volunteers/applications/${applicationId}`,
        trackingToken
          ? { method: 'GET', headers: { 'X-Tracking-Token': trackingToken } }
          : 'GET'
      );
    },

    updateApplication: (
      applicationId: string,
      payload: VolunteerApplicationUpdateRequest,
      trackingToken?: string
    ): Promise<VolunteerApplicationDetailDTO> => {
      return this.request<VolunteerApplicationDetailDTO>(
        `/volunteers/applications/${applicationId}`,
        trackingToken
          ? {
              method: 'PATCH',
              body: JSON.stringify(payload),
              headers: { 'X-Tracking-Token': trackingToken },
            }
          : 'PATCH',
        trackingToken ? undefined : payload
      );
    },

    withdrawApplication: (
      applicationId: string,
      reason?: string,
      trackingToken?: string
    ): Promise<VolunteerApplicationSummaryDTO> => {
      const qs = reason ? `?reason=${encodeURIComponent(reason)}` : '';
      return this.request<VolunteerApplicationSummaryDTO>(
        `/volunteers/applications/${applicationId}/withdraw${qs}`,
        trackingToken
          ? {
              method: 'POST',
              body: JSON.stringify({}),
              headers: { 'X-Tracking-Token': trackingToken },
            }
          : 'POST',
        trackingToken ? undefined : {}
      );
    },

    uploadDocument: (
      applicationId: string,
      payload: InlineSupportingDocumentInput,
      trackingToken?: string
    ): Promise<VolunteerApplicationDocumentDTO> => {
      return this.request<VolunteerApplicationDocumentDTO>(
        `/volunteers/applications/${applicationId}/documents`,
        trackingToken
          ? {
              method: 'POST',
              body: JSON.stringify(payload),
              headers: { 'X-Tracking-Token': trackingToken },
            }
          : 'POST',
        trackingToken ? undefined : payload
      );
    },

    getDocumentFileUrl: (applicationId: string, documentId: string, download = false): string => {
      const qs = download ? '?download=true' : '';
      return this.buildUrl(`/volunteers/applications/${applicationId}/documents/${documentId}/file${qs}`);
    },

    fetchDocumentFile: (
      applicationId: string,
      documentId: string,
      options?: { trackingToken?: string; download?: boolean; signal?: AbortSignal }
    ): Promise<BinaryDocumentResponse> => {
      return this.fetchBinary(
        `/volunteers/applications/${applicationId}/documents/${documentId}/file`,
        {
          params: options?.download ? { download: true } : undefined,
          headers: options?.trackingToken
            ? { 'X-Tracking-Token': options.trackingToken }
            : undefined,
          signal: options?.signal,
        }
      );
    },

    getOrgGovIdFileUrl: (
      organizationId: string,
      applicationId: string,
      side: 'front' | 'back',
      download = false
    ): string => {
      const qs = download ? '?download=true' : '';
      return this.buildUrl(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/government-id/file/${side}${qs}`
      );
    },

    fetchOrgGovIdFile: (
      organizationId: string,
      applicationId: string,
      side: 'front' | 'back',
      options?: { download?: boolean; signal?: AbortSignal }
    ): Promise<BinaryDocumentResponse> => {
      return this.fetchBinary(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/government-id/file/${side}`,
        {
          params: options?.download ? { download: true } : undefined,
          signal: options?.signal,
        }
      );
    },

    reviewOrgGovId: (
      organizationId: string,
      applicationId: string,
      payload: GovernmentIDReviewRequest
    ): Promise<GovernmentIDMetadataDTO> => {
      return this.request<GovernmentIDMetadataDTO>(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/government-id/review`,
        'POST',
        payload
      );
    },

    getOrgDocumentFileUrl: (
      organizationId: string,
      applicationId: string,
      documentId: string,
      download = false
    ): string => {
      const qs = download ? '?download=true' : '';
      return this.buildUrl(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/documents/${documentId}/file${qs}`
      );
    },

    fetchOrgDocumentFile: (
      organizationId: string,
      applicationId: string,
      documentId: string,
      options?: { download?: boolean; signal?: AbortSignal }
    ): Promise<BinaryDocumentResponse> => {
      return this.fetchBinary(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/documents/${documentId}/file`,
        {
          params: options?.download ? { download: true } : undefined,
          signal: options?.signal,
        }
      );
    },

    lookupInvitation: (
      inviteCode: string
    ): Promise<VolunteerInvitationPublicLookupDTO> => {
      return this.request<VolunteerInvitationPublicLookupDTO>(
        `/volunteers/invitations/lookup?invite_code=${encodeURIComponent(inviteCode)}`
      );
    },

    acceptInvitation: (payload: {
      invite_code: string;
      challenge_id: string;
      otp_code: string;
      full_name?: string;
    }): Promise<VolunteerInvitationAcceptResponse> => {
      return this.request<VolunteerInvitationAcceptResponse>(
        '/volunteers/invitations/accept',
        'POST',
        payload
      );
    },

    resignMembership: (
      membershipId: string,
      reason: string
    ): Promise<MemberSummaryDTO> => {
      return this.request<MemberSummaryDTO>(
        `/me/memberships/${membershipId}/resign`,
        'POST',
        { reason }
      );
    },

    getDashboardSummary: (
      organizationId: string
    ): Promise<VolunteerDashboardSummaryDTO> => {
      return this.request<VolunteerDashboardSummaryDTO>(
        `/organizations/${organizationId}/volunteers/dashboard`
      );
    },

    listOrgApplications: (
      organizationId: string,
      params?: {
        search?: string;
        status?: string;
        branch_id?: string;
        sort?: string;
        page?: number;
        page_size?: number;
      }
    ): Promise<VolunteerApplicationListResponse> => {
      const qs = new URLSearchParams();
      if (params?.search) qs.set('search', params.search);
      if (params?.status && params.status !== 'all') qs.set('status', params.status);
      if (params?.branch_id && params.branch_id !== 'all') qs.set('branch_id', params.branch_id);
      if (params?.sort) qs.set('sort', params.sort);
      if (params?.page) qs.set('page', String(params.page));
      if (params?.page_size) qs.set('page_size', String(params.page_size));
      const suffix = qs.toString() ? `?${qs.toString()}` : '';
      return this.request<VolunteerApplicationListResponse>(
        `/organizations/${organizationId}/volunteers/applications${suffix}`
      );
    },

    getOrgApplication: (
      organizationId: string,
      applicationId: string
    ): Promise<VolunteerApplicationDetailDTO> => {
      return this.request<VolunteerApplicationDetailDTO>(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}`
      );
    },

    reviewOrgApplication: (
      organizationId: string,
      applicationId: string,
      payload: {
        decision: VolunteerApplicationStatus;
        branch_id?: string | null;
        reason?: string | null;
        internal_notes?: string | null;
      }
    ): Promise<VolunteerApplicationDetailDTO> => {
      return this.request<VolunteerApplicationDetailDTO>(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/review`,
        'POST',
        payload
      );
    },

    updateBackgroundCheck: (
      organizationId: string,
      applicationId: string,
      payload: {
        status: BackgroundCheckStatus;
        notes?: string | null;
      }
    ): Promise<VolunteerApplicationDetailDTO> => {
      return this.request<VolunteerApplicationDetailDTO>(
        `/organizations/${organizationId}/volunteers/applications/${applicationId}/background-check`,
        'PATCH',
        payload
      );
    },

    directRegister: (
      organizationId: string,
      payload: DirectRegisterVolunteerRequest
    ): Promise<DirectRegisterVolunteerResponse> => {
      return this.request<DirectRegisterVolunteerResponse>(
        `/organizations/${organizationId}/volunteers/direct-register`,
        'POST',
        payload
      );
    },
  };

  ai = {
    getStatus: (): Promise<AIGatewayStatusDTO> => {
      return this.request<AIGatewayStatusDTO>('/ai/status');
    },
  };

  // ============================================================================
  // MT-07 Increment 3: Stages F & G — Assistance Delivery, Verification & Impact
  // ============================================================================

  public readonly deliveries = {
    listOrganizationDeliveries: (
      organizationId: string,
      params?: {
        status?: DeliveryStatus | string;
        need_id?: string;
        collaboration_id?: string;
        branch_id?: string;
      }
    ): Promise<DeliveryListResponse> => {
      const sp = new URLSearchParams();
      if (params?.status && params.status !== 'all') sp.set('status', params.status);
      if (params?.need_id) sp.set('need_id', params.need_id);
      if (params?.collaboration_id) sp.set('collaboration_id', params.collaboration_id);
      if (params?.branch_id) sp.set('branch_id', params.branch_id);
      const qs = sp.toString() ? `?${sp.toString()}` : '';
      return this.request<DeliveryListResponse>(
        `/organizations/${organizationId}/deliveries${qs}`
      );
    },

    createOrganizationDelivery: (
      organizationId: string,
      payload: DeliveryCreateInput,
      idempotencyKey?: string
    ): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(
        `/organizations/${organizationId}/deliveries`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
          headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
        }
      );
    },

    listMyDeliveries: (params?: {
      status?: DeliveryStatus | string;
    }): Promise<DeliveryListResponse> => {
      const sp = new URLSearchParams();
      if (params?.status && params.status !== 'all') sp.set('status', params.status);
      const qs = sp.toString() ? `?${sp.toString()}` : '';
      return this.request<DeliveryListResponse>(`/me/deliveries${qs}`);
    },

    getDetail: (deliveryId: string): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(`/deliveries/${deliveryId}`);
    },

    dispatch: (
      deliveryId: string,
      payload: DeliveryDispatchInput
    ): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(
        `/deliveries/${deliveryId}/dispatch`,
        'POST',
        payload
      );
    },

    report: (
      deliveryId: string,
      payload: DeliveryReportInput
    ): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(
        `/deliveries/${deliveryId}/report`,
        'POST',
        payload
      );
    },

    uploadEvidence: (
      deliveryId: string,
      payload: DeliveryEvidenceUploadInput
    ): Promise<DeliveryEvidenceSummaryDTO> => {
      return this.request<DeliveryEvidenceSummaryDTO>(
        `/deliveries/${deliveryId}/evidence`,
        'POST',
        payload
      );
    },

    getEvidenceFileUrl: (
      deliveryId: string,
      evidenceId: string,
      download = false
    ): string => {
      const qs = download ? '?download=true' : '';
      return this.buildUrl(`/deliveries/${deliveryId}/evidence/${evidenceId}/file${qs}`);
    },

    fetchEvidenceFile: (
      deliveryId: string,
      evidenceId: string,
      options?: { download?: boolean; signal?: AbortSignal }
    ): Promise<BinaryDocumentResponse> => {
      return this.fetchBinary(`/deliveries/${deliveryId}/evidence/${evidenceId}/file`, {
        params: options?.download ? { download: true } : undefined,
        signal: options?.signal,
      });
    },

    reviewEvidence: (
      deliveryId: string,
      evidenceId: string,
      payload: DeliveryEvidenceReviewInput
    ): Promise<DeliveryEvidenceSummaryDTO> => {
      return this.request<DeliveryEvidenceSummaryDTO>(
        `/deliveries/${deliveryId}/evidence/${evidenceId}/review`,
        'POST',
        payload
      );
    },

    verify: (
      deliveryId: string,
      payload: DeliveryVerifyInput
    ): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(
        `/deliveries/${deliveryId}/verify`,
        'POST',
        payload
      );
    },

    cancel: (
      deliveryId: string,
      payload: DeliveryCancelInput
    ): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(
        `/deliveries/${deliveryId}/cancel`,
        'POST',
        payload
      );
    },

    reverse: (
      deliveryId: string,
      payload: DeliveryReversalInput
    ): Promise<AssistanceDeliveryDetailDTO> => {
      return this.request<AssistanceDeliveryDetailDTO>(
        `/deliveries/${deliveryId}/reverse`,
        'POST',
        payload
      );
    },

    getImpactSummary: (params?: {
      organization_id?: string;
      branch_id?: string;
      need_id?: string;
      collaboration_id?: string;
      category?: string;
      date_from?: string;
      date_to?: string;
    }): Promise<NeedImpactSummaryResponse> => {
      const sp = new URLSearchParams();
      if (params?.organization_id) sp.set('organization_id', params.organization_id);
      if (params?.branch_id) sp.set('branch_id', params.branch_id);
      if (params?.need_id) sp.set('need_id', params.need_id);
      if (params?.collaboration_id) sp.set('collaboration_id', params.collaboration_id);
      if (params?.category) sp.set('category', params.category);
      if (params?.date_from) sp.set('date_from', params.date_from);
      if (params?.date_to) sp.set('date_to', params.date_to);
      const qs = sp.toString() ? `?${sp.toString()}` : '';
      return this.request<NeedImpactSummaryResponse>(`/deliveries/impact/summary${qs}`);
    },

    summarizeImpact: (
      payload: ImpactAISummaryRequest
    ): Promise<ImpactAISummaryResponse> => {
      return this.request<ImpactAISummaryResponse>(
        '/deliveries/impact/ai-summary',
        'POST',
        payload
      );
    },
  };
}

export const UniteCareApiClient = ApiClient;
export type UniteCareApiClient = ApiClient;
