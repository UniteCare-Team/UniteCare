/**
 * Mobile OTP Authentication, Registration, Government ID, and Field Worker Service for UniteCare Android.
 *
 * Uses WP5-C Bearer token authentication (never NGO Portal cookies).
 */

import type {
  FieldSubmissionDTO,
  GovernmentIDMetadataDTO,
  GovernmentIDType,
  MemberSummaryDTO,
  VolunteerInvitationDTO,
} from '@unitecare/api-client';

export interface CountryOption {
  code: string;
  label: string;
  iso: string;
}

export const SUPPORTED_COUNTRIES: CountryOption[] = [
  { code: '+91', label: 'India (+91)', iso: 'IN' },
  { code: '+880', label: 'Bangladesh (+880)', iso: 'BD' },
  { code: '+977', label: 'Nepal (+977)', iso: 'NP' },
  { code: '+94', label: 'Sri Lanka (+94)', iso: 'LK' },
  { code: '+1', label: 'United States (+1)', iso: 'US' },
  { code: '+44', label: 'United Kingdom (+44)', iso: 'GB' },
  { code: '+971', label: 'UAE (+971)', iso: 'AE' },
];

export interface OTPRequestResponse {
  status: string;
  message: string;
  challenge_id: string | null;
  resend_cooldown_seconds: number;
  expires_in_seconds: number;
}

export interface OTPLoginResponse {
  status: string;
  user_id: string;
  auth_method: string;
  assurance_level: string;
  mfa_verified: boolean;
  is_restricted: boolean;
  roles: string[];
  member_code?: string | null;
  membership_status?: string | null;
  active_organization_id?: string | null;
  active_branch_id?: string | null;
  access_token: string;
  session: {
    session_id: string;
    auth_method: string;
    original_auth_method: string;
    assurance_level: string;
    mfa_verified: boolean;
  } | null;
}

export interface OTPRegisterPayload {
  challenge_id: string;
  otp_code: string;
  role_code: 'volunteer' | 'independent_social_worker' | 'field_reporter';
  scope_type?: 'platform' | 'organization' | 'branch';
  full_name: string;
  account_category: 'volunteer' | 'independent_worker';
  invite_code?: string;
  organization_id?: string;
  branch_id?: string;
  skills?: string[];
  languages?: string[];
  availability?: string;
  experience_summary?: string;
  location_city?: string;
  location_state?: string;
  location_postal_code?: string;
  emergency_contact_name?: string;
  emergency_contact_phone?: string;
}

export interface OTPRegisterResponse {
  status: string;
  user_id: string;
  identifier_id: string;
  phone: string;
  role_code: string;
  scope_type: string;
  member_code?: string | null;
  membership_status?: string | null;
  organization_id?: string | null;
  branch_id?: string | null;
  access_token: string;
  session: OTPLoginResponse['session'];
}

export interface MobileUserProfile {
  user_id: string;
  full_name?: string | null;
  phone?: string | null;
  account_status: string;
  member_code?: string | null;
  account_category?: 'volunteer' | 'independent_worker' | null;
  roles: string[];
  skills: string[];
  languages: string[];
  availability?: string | null;
  experience_summary?: string | null;
  location_city?: string | null;
  location_state?: string | null;
  location_postal_code?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  government_id?: GovernmentIDMetadataDTO | null;
  memberships: MemberSummaryDTO[];
}

export interface GovernmentIDUploadPayload {
  document_type: GovernmentIDType;
  document_number?: string;
  front_file_name: string;
  front_mime_type: string;
  front_content_base64: string;
  back_file_name?: string;
  back_mime_type?: string;
  back_content_base64?: string;
}

export interface SecureTokenStore {
  getToken(): string | null;
  setToken(token: string | null): void;
}

export class MemoryTokenStore implements SecureTokenStore {
  private token: string | null = null;
  getToken(): string | null {
    return this.token;
  }
  setToken(token: string | null): void {
    this.token = token;
  }
}

export function formatE164Phone(rawInput: string, defaultCountryCode = '+91'): string {
  const cleaned = rawInput.replace(/[\s\-()]/g, '');
  if (!cleaned) return '';
  if (cleaned.startsWith('+')) {
    return cleaned;
  }
  const digits = cleaned.replace(/\D/g, '').replace(/^0+/, '');
  return `${defaultCountryCode}${digits}`;
}

export function isValidE164Phone(phone: string): boolean {
  return /^\+[1-9]\d{6,14}$/.test(phone);
}

export class MobileAuthService {
  private baseUrl: string;
  private tokenStore: SecureTokenStore;

  constructor(
    baseUrl: string = '/api/v1',
    tokenStore: SecureTokenStore = new MemoryTokenStore()
  ) {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
    this.tokenStore = tokenStore;
  }

  getAccessToken(): string | null {
    return this.tokenStore.getToken();
  }

  setAccessToken(token: string | null): void {
    this.tokenStore.setToken(token);
  }

  private async request<T>(
    path: string,
    method: 'GET' | 'POST' | 'PATCH' = 'GET',
    body?: unknown,
    extraHeaders?: Record<string, string>
  ): Promise<T> {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(extraHeaders || {}),
    };
    const token = this.tokenStore.getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const res = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const err: Error & { status?: number } = new Error(
        errData.detail || `Request failed (${res.status})`
      );
      err.status = res.status;
      throw err;
    }

    if (res.status === 204) {
      return undefined as T;
    }
    return res.json();
  }

  async requestOtp(
    phone: string,
    purpose: 'login' | 'registration' = 'login',
    locale: 'en' | 'hi' | 'bn' = 'en'
  ): Promise<OTPRequestResponse> {
    return this.request<OTPRequestResponse>('/auth/otp/request', 'POST', {
      phone,
      purpose,
      locale,
    });
  }

  async loginWithOtp(challengeId: string, otpCode: string): Promise<OTPLoginResponse> {
    const resp = await this.request<OTPLoginResponse>('/auth/otp/login', 'POST', {
      challenge_id: challengeId,
      otp_code: otpCode,
    });
    if (resp.access_token) {
      this.tokenStore.setToken(resp.access_token);
    }
    return resp;
  }

  async registerWithOtp(
    payload: OTPRegisterPayload,
    idempotencyKey?: string
  ): Promise<OTPRegisterResponse> {
    const headers = idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined;
    const resp = await this.request<OTPRegisterResponse>(
      '/auth/otp/register',
      'POST',
      payload,
      headers
    );
    if (resp.access_token) {
      this.tokenStore.setToken(resp.access_token);
    }
    return resp;
  }

  async getMyProfile(): Promise<MobileUserProfile> {
    return this.request<MobileUserProfile>('/me/profile', 'GET');
  }

  async uploadGovernmentId(
    payload: GovernmentIDUploadPayload
  ): Promise<GovernmentIDMetadataDTO> {
    return this.request<GovernmentIDMetadataDTO>('/me/government-id', 'POST', payload);
  }

  async listMyInvitations(): Promise<VolunteerInvitationDTO[]> {
    return this.request<VolunteerInvitationDTO[]>('/me/invitations', 'GET');
  }

  async redeemInvitation(inviteCode: string): Promise<MemberSummaryDTO> {
    return this.request<MemberSummaryDTO>('/me/invitations/redeem', 'POST', {
      invite_code: inviteCode,
    });
  }

  async createMembershipRequest(payload: {
    organization_id: string;
    branch_id?: string;
    message?: string;
  }): Promise<MemberSummaryDTO> {
    return this.request<MemberSummaryDTO>('/me/membership-requests', 'POST', payload);
  }

  async createFieldSubmission(payload: {
    title: string;
    category: string;
    description: string;
    location_text?: string;
    urgency?: 'low' | 'medium' | 'high' | 'critical';
    selected_organization_ids: string[];
  }): Promise<FieldSubmissionDTO> {
    return this.request<FieldSubmissionDTO>('/submissions', 'POST', payload);
  }

  async listMySubmissions(): Promise<FieldSubmissionDTO[]> {
    return this.request<FieldSubmissionDTO[]>('/submissions/mine', 'GET');
  }

  async requestPhoneChange(newPhone: string): Promise<OTPRequestResponse> {
    return this.request<OTPRequestResponse>('/auth/otp/phone-change/request', 'POST', {
      new_phone: newPhone,
    });
  }

  async verifyPhoneChange(challengeId: string, otpCode: string): Promise<unknown> {
    return this.request('/auth/otp/phone-change/verify', 'POST', {
      challenge_id: challengeId,
      otp_code: otpCode,
    });
  }

  async logout(): Promise<void> {
    try {
      await this.request('/auth/logout', 'POST', {});
    } catch {
      // Clear local token even if session already expired
    } finally {
      this.tokenStore.setToken(null);
    }
  }
}
