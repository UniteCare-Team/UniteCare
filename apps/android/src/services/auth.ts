/**
 * UniteCare Mobile Authentication & Session Service
 *
 * Wraps the shared @unitecare/api-client directly and integrates with canonical
 * WP5-C Mobile OTP, WP5-D Bearer Sessions, WP6-B/WP6-C NGO Membership Requests &
 * Invitations, and backend-authoritative capability resolution.
 */

import {
  ApiClient,
  ApiError,
  ForbiddenError,
  RateLimitError,
  UnauthorizedError,
  type AssistanceDeliveryDetailDTO,
  type AssignmentCompleteInput,
  type AssignmentProgressUpdateInput,
  type AvailabilityStatusResponse,
  type AvailabilityUpdateInput,
  type DeliveryEvidenceSummaryDTO,
  type DeliveryEvidenceUploadInput,
  type DeliveryListResponse,
  type DeliveryReportInput,
  type EligibleOrganizationListResponse,
  type IntegratedMembershipRequestCreate,
  type InvitationDetailsResponse,
  type AcceptInvitationResponse,
  type LogoutAllResponse,
  type MembershipRequestDTO,
  type NgoDashboardResponse,
  type OTPLoginResponse,
  type OTPPurpose,
  type OTPRegisterResponse,
  type OTPRequestResponse,
  type PhoneChangeResponse,
  type UserProfileDTO,
  type VolunteerTaskAssignmentActionResponse,
  type VolunteerTaskAssignmentListResponse,
  type WorkerProfileUpdateInput,
} from '@unitecare/api-client';

import { resolveApiBaseUrl } from '../config/env';
import {
  MemorySecureSessionStorage,
  type SecureSessionStorage,
} from '../storage/secureSessionStorage';
import {
  resolveUserCapabilities,
  type MobileCapability,
  type ResolvedUserCapabilities,
} from './capabilities';

export interface RequestOtpResponse {
  status: string;
  message: string;
  challenge_id: string;
  resend_cooldown_seconds: number;
  expires_in_seconds: number;
}

export interface VerifyOtpResponse {
  status: string;
  user_id: string;
  auth_method: string;
  assurance_level: string;
  mfa_verified: boolean;
  is_restricted: boolean;
  roles: string[];
  session: {
    session_id: string;
    auth_method: string;
  } | null;
  access_token?: string | null;
}

export type AuthFailureCategory =
  | 'invalid_otp'
  | 'challenge_expired'
  | 'challenge_locked'
  | 'challenge_consumed'
  | 'rate_limited'
  | 'volunteer_approval_required'
  | 'account_blocked'
  | 'session_expired'
  | 'network_or_service'
  | 'validation'
  | 'unknown';

export interface ClassifiedAuthError {
  category: AuthFailureCategory;
  message: string;
  status?: number;
}

export type IndependentRegistrationRole =
  | 'independent_social_worker'
  | 'field_reporter'
  | 'donor';

export type MobileOnboardingProfile =
  | 'ngo_volunteer'
  | 'ngo_field_worker'
  | 'independent_field_reporter'
  | 'independent_social_worker'
  | 'donor';

export interface MobileAuthServiceOptions {
  baseUrl?: string;
  apiClient?: ApiClient;
  secureStorage?: SecureSessionStorage;
  fetchFn?: typeof fetch;
}

/**
 * Formats a phone number to E.164 format.
 * Preserved for backward compatibility with existing mobile auth utilities.
 */
export function formatE164Phone(rawPhone: string, defaultCountryCode = '+91'): string {
  let cleaned = rawPhone.replace(/[\s\-()]/g, '');
  if (!cleaned.startsWith('+')) {
    if (cleaned.startsWith('0')) {
      cleaned = cleaned.substring(1);
    }
    cleaned = `${defaultCountryCode}${cleaned}`;
  }
  return cleaned;
}

/**
 * Validates canonical E.164 international phone format (+ followed by 7 to 15 digits).
 */
export function isValidE164Phone(phone: string): boolean {
  return /^\+[1-9]\d{6,14}$/.test(phone);
}

/**
 * Strips spaces/hyphens/parentheses while requiring the user to supply an explicit
 * international '+' calling code per WP5-A/WP5-C contract (never silently guessing a country).
 */
export function normalizeExplicitInternationalPhone(rawPhone: string): string {
  return rawPhone.trim().replace(/[\s\-()]/g, '');
}

export interface PhoneCountryOption {
  code: string;
  label: string;
  shortLabel: string;
  sample: string;
}

export const PHONE_COUNTRY_OPTIONS: readonly PhoneCountryOption[] = [
  { code: '+91', label: 'India (+91)', shortLabel: 'IN +91', sample: '98765 43210' },
  { code: '+880', label: 'Bangladesh (+880)', shortLabel: 'BD +880', sample: '1712 345678' },
  { code: '+977', label: 'Nepal (+977)', shortLabel: 'NP +977', sample: '980 1234567' },
  { code: '+1', label: 'US / Canada (+1)', shortLabel: 'US +1', sample: '555 019 2831' },
  { code: '+44', label: 'United Kingdom (+44)', shortLabel: 'UK +44', sample: '7700 900077' },
  { code: 'other', label: 'Other (+Code)', shortLabel: 'Other +', sample: '+65 9123 4567' },
] as const;

/**
 * Composes an international E.164 phone number from a selected country code
 * (or explicit '+' prefix when `countryCode === 'other'` or user pastes a '+' number).
 */
export function composePhoneWithCountryCode(
  countryCode: string,
  rawInput: string
): string {
  const cleaned = normalizeExplicitInternationalPhone(rawInput);
  if (!cleaned) return '';
  if (cleaned.startsWith('+')) {
    return cleaned;
  }
  if (countryCode === 'other' || !countryCode.startsWith('+')) {
    return cleaned;
  }
  const digits = cleaned.replace(/^0+/, '').replace(/\D/g, '');
  if (!digits) return '';
  return `${countryCode}${digits}`;
}

export function classifyAuthError(err: unknown): ClassifiedAuthError {
  if (err instanceof UnauthorizedError) {
    return {
      category: 'session_expired',
      message: err.detail || err.message,
      status: err.status,
    };
  }
  if (err instanceof RateLimitError) {
    return {
      category: 'rate_limited',
      message: err.detail || err.message,
      status: err.status,
    };
  }
  if (err instanceof ForbiddenError) {
    const text = (err.detail || err.message || '').toLowerCase();
    if (
      text.includes('membership') ||
      text.includes('volunteer') ||
      text.includes('ngo') ||
      text.includes('branch')
    ) {
      return {
        category: 'volunteer_approval_required',
        message: err.detail || err.message,
        status: err.status,
      };
    }
    return {
      category: 'account_blocked',
      message: err.detail || err.message,
      status: err.status,
    };
  }
  if (err instanceof ApiError) {
    const text = (err.detail || err.message || '').toLowerCase();
    if (err.status === 423 || text.includes('locked')) {
      return {
        category: 'challenge_locked',
        message: err.detail || err.message,
        status: err.status,
      };
    }
    if (err.status === 409 && text.includes('consumed')) {
      return {
        category: 'challenge_consumed',
        message: err.detail || err.message,
        status: err.status,
      };
    }
    if (text.includes('expired')) {
      return {
        category: 'challenge_expired',
        message: err.detail || err.message,
        status: err.status,
      };
    }
    if (text.includes('invalid otp') || text.includes('attempts remaining')) {
      return {
        category: 'invalid_otp',
        message: err.detail || err.message,
        status: err.status,
      };
    }
    if (err.status >= 500 || err.status === 0) {
      return {
        category: 'network_or_service',
        message: err.detail || err.message,
        status: err.status,
      };
    }
    return {
      category: 'validation',
      message: err.detail || err.message,
      status: err.status,
    };
  }
  return {
    category: 'unknown',
    message: err instanceof Error ? err.message : 'An unexpected error occurred.',
  };
}

export class MobileAuthService {
  public readonly api: ApiClient;
  private readonly storage: SecureSessionStorage;

  constructor(optionsOrBaseUrl?: string | MobileAuthServiceOptions) {
    const opts: MobileAuthServiceOptions =
      typeof optionsOrBaseUrl === 'string'
        ? { baseUrl: optionsOrBaseUrl }
        : (optionsOrBaseUrl ?? {});

    this.storage = opts.secureStorage ?? new MemorySecureSessionStorage();
    this.api =
      opts.apiClient ??
      new ApiClient({
        baseUrl: resolveApiBaseUrl(opts.baseUrl),
        fetchFn: opts.fetchFn,
        getBearerToken: () => this.storage.getBearerToken(),
      });
  }

  /**
   * Request a 6-digit SMS OTP challenge via canonical WP5-C endpoint.
   * Requires explicit E.164 format (+countrycode...).
   */
  async requestOtp(
    phone: string,
    purpose: OTPPurpose = 'login'
  ): Promise<RequestOtpResponse> {
    const normalized = normalizeExplicitInternationalPhone(phone);
    if (!isValidE164Phone(normalized)) {
      throw new Error(
        'Invalid E.164 phone number format. Must start with explicit international country code (e.g. +919876543210).'
      );
    }

    const res: OTPRequestResponse = await this.api.auth.requestOtp({
      phone: normalized,
      purpose,
    });

    if (!res.challenge_id) {
      throw new Error(res.message || 'Unable to create verification challenge.');
    }

    return {
      status: res.status,
      message: res.message,
      challenge_id: res.challenge_id,
      resend_cooldown_seconds: res.resend_cooldown_seconds,
      expires_in_seconds: res.expires_in_seconds,
    };
  }

  /**
   * Verify OTP and establish an Android Bearer session (ClientType.ANDROID).
   * Persists the Bearer token strictly in Expo SecureStore.
   */
  async loginWithOtp(challengeId: string, otpCode: string): Promise<VerifyOtpResponse> {
    const trimmed = otpCode.trim();
    if (!/^\d{6}$/.test(trimmed)) {
      throw new Error('Verification code must be exactly 6 numeric digits.');
    }

    const res: OTPLoginResponse = await this.api.auth.loginWithOtp({
      challenge_id: challengeId,
      otp_code: trimmed,
      client_type: 'android',
    });

    if (!res.access_token) {
      throw new Error(
        'Mobile session token was not issued by the server. Please try again.'
      );
    }

    await this.storage.setBearerToken(res.access_token);
    this.api.setBearerToken(res.access_token);
    await this.storage.setMetadata({
      userId: res.user_id,
      sessionId: typeof res.session?.session_id === 'string' ? res.session.session_id : undefined,
      savedAt: new Date().toISOString(),
    });

    return {
      status: res.status,
      user_id: res.user_id,
      auth_method: res.auth_method,
      assurance_level: res.assurance_level,
      mfa_verified: res.mfa_verified,
      is_restricted: res.is_restricted,
      roles: res.roles,
      session: res.session
        ? {
            session_id: String(res.session.session_id ?? ''),
            auth_method: String(res.session.auth_method ?? res.auth_method),
          }
        : null,
      access_token: res.access_token,
    };
  }

  /**
   * Register or attach an independent social worker / field reporter capability on a canonical identity.
   * Note: Volunteer self-activation is intentionally not performed here because volunteers require
   * explicit NGO approval via Path A membership request or Path B NGO pre-enrollment invitation.
   */
  async registerIndependentWithOtp(
    challengeId: string,
    otpCode: string,
    roleCode: IndependentRegistrationRole
  ): Promise<OTPRegisterResponse> {
    const trimmed = otpCode.trim();
    if (!/^\d{6}$/.test(trimmed)) {
      throw new Error('Verification code must be exactly 6 numeric digits.');
    }

    const res = await this.api.auth.registerWithOtp({
      challenge_id: challengeId,
      otp_code: trimmed,
      role_code: roleCode,
      scope_type: 'platform',
    });

    if (!res.access_token) {
      throw new Error('Mobile session token was not issued after registration.');
    }

    await this.storage.setBearerToken(res.access_token);
    this.api.setBearerToken(res.access_token);
    await this.storage.setMetadata({
      userId: res.user_id,
      sessionId: typeof res.session?.session_id === 'string' ? res.session.session_id : undefined,
      phone: res.phone,
      lastCapability: roleCode === 'donor' ? 'donor' : 'independent',
      savedAt: new Date().toISOString(),
    });

    return res;
  }

  /**
   * Hydrate the active session and resolve authoritative capabilities strictly from backend APIs.
   * Returns null if no local Bearer token exists.
   * Throws UnauthorizedError if the stored token is expired or revoked.
   */
  async hydrateSession(hints?: {
    isRestricted?: boolean;
    roles?: string[];
  }): Promise<ResolvedUserCapabilities | null> {
    const token = await this.storage.getBearerToken();
    if (!token) {
      this.api.setBearerToken(null);
      return null;
    }

    this.api.setBearerToken(token);

    let sessionMeta;
    try {
      sessionMeta = await this.api.auth.getSession();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        await this.clearLocalSession();
      }
      throw err;
    }

    // Fetch authoritative context from backend (available to all authenticated principals)
    const officerContext = await this.api.needsOfficer.getContext();

    // Fetch NGO dashboard & membership requests (non-fatal 403 for restricted accounts)
    let dashboard: NgoDashboardResponse | null = null;
    let detectedRestricted = Boolean(hints?.isRestricted);

    try {
      dashboard = await this.api.getMyNgoDashboard();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        await this.clearLocalSession();
        throw err;
      }
      if (err instanceof ForbiddenError) {
        if ((err.detail || '').toLowerCase().includes('restricted')) {
          detectedRestricted = true;
        }
      }
    }

    let membershipRequests: MembershipRequestDTO[] = [];
    try {
      const reqResp = await this.api.onboarding.listMyMembershipRequests();
      membershipRequests = reqResp.items ?? [];
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        await this.clearLocalSession();
        throw err;
      }
      if (err instanceof ForbiddenError) {
        if ((err.detail || '').toLowerCase().includes('restricted')) {
          detectedRestricted = true;
        }
      }
    }

    // Fetch authoritative canonical member profile (member_code, memberships, skills) & pending invitations
    const [userProfile, pendingInvitations] = await Promise.all([
      this.api.members.getMyProfile().catch(() => null),
      this.api.members.listMyInvitations().catch(() => []),
    ]);

    const resolved = resolveUserCapabilities({
      session: sessionMeta,
      officerContext,
      dashboard,
      membershipRequests,
      userProfile,
      pendingInvitations,
      loginHintRestricted: detectedRestricted,
      loginHintRoles: hints?.roles,
    });

    const existingMeta = await this.storage.getMetadata();
    await this.storage.setMetadata({
      userId: resolved.userId,
      sessionId: sessionMeta.session_id,
      phone: resolved.phone,
      lastCapability: existingMeta?.lastCapability ?? resolved.defaultCapability ?? undefined,
      savedAt: new Date().toISOString(),
    });

    return resolved;
  }

  async getStoredPreferredCapability(): Promise<MobileCapability | null> {
    const meta = await this.storage.getMetadata();
    return meta?.lastCapability ?? null;
  }

  async setStoredPreferredCapability(
    userId: string,
    capability: MobileCapability
  ): Promise<void> {
    const existing = await this.storage.getMetadata();
    await this.storage.setMetadata({
      userId,
      sessionId: existing?.sessionId,
      phone: existing?.phone,
      lastCapability: capability,
      savedAt: new Date().toISOString(),
    });
  }

  /**
   * Request OTP for updating the authenticated user's primary phone number.
   */
  async requestPhoneChange(newPhone: string): Promise<OTPRequestResponse> {
    const normalized = normalizeExplicitInternationalPhone(newPhone);
    if (!isValidE164Phone(normalized)) {
      throw new Error(
        'Invalid E.164 phone number format. Must include explicit international country code (e.g. +919876543210).'
      );
    }
    return this.api.auth.requestPhoneChange({ new_phone: normalized });
  }

  /**
   * Verify phone-change OTP and promote new phone to primary on canonical identity.
   */
  async verifyPhoneChange(
    challengeId: string,
    otpCode: string
  ): Promise<PhoneChangeResponse> {
    const trimmed = otpCode.trim();
    if (!/^\d{6}$/.test(trimmed)) {
      throw new Error('Verification code must be exactly 6 numeric digits.');
    }
    return this.api.auth.verifyPhoneChange({
      challenge_id: challengeId,
      otp_code: trimmed,
    });
  }

  /**
   * Path A Volunteer Onboarding: discover verified active NGOs open for membership requests.
   */
  async listEligibleOrganizations(
    search?: string
  ): Promise<EligibleOrganizationListResponse> {
    return this.api.onboarding.listEligibleOrganizations({
      search: search?.trim() || undefined,
      limit: 50,
    });
  }

  /**
   * Path A Volunteer Onboarding: submit a volunteer membership request to an existing verified NGO.
   */
  async submitVolunteerMembershipRequest(
    payload: Omit<IntegratedMembershipRequestCreate, 'requested_role'>
  ): Promise<MembershipRequestDTO> {
    return this.api.onboarding.submitMembershipRequest({
      ...payload,
      requested_role: 'volunteer',
    });
  }

  /**
   * Path B NGO Pre-Enrollment: inspect an NGO-issued invitation token.
   */
  async getInvitationDetails(token: string): Promise<InvitationDetailsResponse> {
    const cleaned = token.trim();
    if (!cleaned) {
      throw new Error('Please enter a valid invitation token.');
    }
    return this.api.invitations.getDetails(cleaned);
  }

  /**
   * Path B NGO Pre-Enrollment: accept an NGO invitation for the currently authenticated canonical account.
   */
  async acceptInvitation(token: string): Promise<AcceptInvitationResponse> {
    const cleaned = token.trim();
    if (!cleaned) {
      throw new Error('Please enter a valid invitation token.');
    }
    return this.api.invitations.accept(cleaned);
  }

  /**
   * Path B / Route C: redeem a phone-bound volunteer invitation code on the authenticated account.
   */
  async redeemVolunteerInvitation(inviteCode: string) {
    const cleaned = inviteCode.trim().toUpperCase();
    if (!cleaned) {
      throw new Error('Please enter a valid volunteer invitation code.');
    }
    return this.api.members.redeemMyInvitation(cleaned);
  }

  /**
   * Formally resign from an active primary NGO membership (preserving history & independent roles).
   */
  async resignMembership(membershipId: string, reason: string) {
    return this.api.volunteers.resignMembership(membershipId, reason);
  }

  /**
   * Update authenticated user's editable profile fields via PATCH /api/v1/me/profile.
   */
  async updateMyProfile(payload: WorkerProfileUpdateInput): Promise<UserProfileDTO> {
    return this.api.members.updateMyProfile(payload);
  }

  /**
   * Get authoritative volunteer availability and assignment lock status.
   */
  async getMyAvailability(): Promise<AvailabilityStatusResponse> {
    return this.api.members.getMyAvailability();
  }

  /**
   * Toggle volunteer availability (rejected by backend when locked by an active assignment).
   */
  async updateMyAvailability(
    payload: AvailabilityUpdateInput
  ): Promise<AvailabilityStatusResponse> {
    return this.api.members.updateMyAvailability(payload);
  }

  /**
   * List NGO-dispatched volunteer assignments and authoritative availability state.
   */
  async listMyVolunteerAssignments(
    statusFilter?: string
  ): Promise<VolunteerTaskAssignmentListResponse> {
    return this.api.members.listMyVolunteerAssignments(statusFilter);
  }

  async acceptMyAssignment(
    assignmentId: string
  ): Promise<VolunteerTaskAssignmentActionResponse> {
    return this.api.members.acceptMyAssignment(assignmentId);
  }

  async declineMyAssignment(
    assignmentId: string,
    reason?: string | null
  ): Promise<VolunteerTaskAssignmentActionResponse> {
    return this.api.members.declineMyAssignment(assignmentId, reason);
  }

  async updateMyAssignmentProgress(
    assignmentId: string,
    payload: AssignmentProgressUpdateInput
  ): Promise<VolunteerTaskAssignmentActionResponse> {
    return this.api.members.updateMyAssignmentProgress(assignmentId, payload);
  }

  async completeMyAssignment(
    assignmentId: string,
    payload: AssignmentCompleteInput
  ): Promise<VolunteerTaskAssignmentActionResponse> {
    return this.api.members.completeMyAssignment(assignmentId, payload);
  }

  async listMyDeliveries(statusFilter?: string): Promise<DeliveryListResponse> {
    return this.api.deliveries.listMyDeliveries(
      statusFilter ? { status: statusFilter } : undefined
    );
  }

  async reportMyDelivery(
    deliveryId: string,
    payload: DeliveryReportInput
  ): Promise<AssistanceDeliveryDetailDTO> {
    return this.api.deliveries.report(deliveryId, payload);
  }

  async uploadMyDeliveryEvidence(
    deliveryId: string,
    payload: DeliveryEvidenceUploadInput
  ): Promise<DeliveryEvidenceSummaryDTO> {
    return this.api.deliveries.uploadEvidence(deliveryId, payload);
  }

  async logout(): Promise<void> {
    try {
      const token = await this.storage.getBearerToken();
      if (token) {
        this.api.setBearerToken(token);
        await this.api.auth.logout();
      }
    } catch {
      // Always revoke local credentials even if network is offline or session already expired
    } finally {
      await this.clearLocalSession();
    }
  }

  async logoutAll(): Promise<LogoutAllResponse | null> {
    let response: LogoutAllResponse | null = null;
    try {
      const token = await this.storage.getBearerToken();
      if (token) {
        this.api.setBearerToken(token);
        response = await this.api.auth.logoutAll();
      }
    } finally {
      await this.clearLocalSession();
    }
    return response;
  }

  async clearLocalSession(): Promise<void> {
    this.api.setBearerToken(null);
    await this.storage.clearAll();
  }
}
