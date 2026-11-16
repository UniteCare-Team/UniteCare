/**
 * UniteCare Mobile Authentication Service
 * Integrates directly with canonical WP5-C Mobile OTP and WP5-D session endpoints.
 */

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
  roles: string[];
  session: {
    session_id: string;
    auth_method: string;
  };
}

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

export function isValidE164Phone(phone: string): boolean {
  // E.164: + followed by 7 to 15 digits
  return /^\+[1-9]\d{6,14}$/.test(phone);
}

export class MobileAuthService {
  private readonly baseUrl: string;

  constructor(baseUrl = 'http://localhost:8000') {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
  }

  async requestOtp(phone: string): Promise<RequestOtpResponse> {
    const formatted = formatE164Phone(phone);
    if (!isValidE164Phone(formatted)) {
      throw new Error('Invalid E.164 phone number format. Must include international country code (e.g. +91).');
    }

    const res = await fetch(`${this.baseUrl}/api/v1/auth/otp/request`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        phone: formatted,
        purpose: 'login',
      }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.message || `Request failed with status ${res.status}`);
    }

    return res.json();
  }

  async loginWithOtp(challengeId: string, otpCode: string): Promise<VerifyOtpResponse> {
    if (!/^\d{6}$/.test(otpCode.trim())) {
      throw new Error('Verification code must be exactly 6 numeric digits.');
    }

    const res = await fetch(`${this.baseUrl}/api/v1/auth/otp/login`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        challenge_id: challengeId,
        otp_code: otpCode.trim(),
      }),
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.message || `Verification failed with status ${res.status}`);
    }

    return res.json();
  }
}

