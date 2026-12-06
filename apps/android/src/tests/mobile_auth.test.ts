import test from 'node:test';
import assert from 'node:assert/strict';
import {
  classifyAuthError,
  formatE164Phone,
  isValidE164Phone,
  MobileAuthService,
  normalizeExplicitInternationalPhone,
} from '../services/auth';
import {
  getLocale,
  setLocale,
  SUPPORTED_LOCALES,
  t,
  translations,
  type TranslationKey,
} from '../localization/i18n';
import { MemorySecureSessionStorage } from '../storage/secureSessionStorage';
import {
  isLoopbackOrEmulatorUrl,
  PRODUCTION_API_BASE_URL,
  resolveApiBaseUrl,
} from '../config/env';

test('Mobile Config: resolves production HTTPS backend URL and rejects emulator loopback in non-dev mode', () => {
  assert.equal(PRODUCTION_API_BASE_URL, 'https://unitecare-backend.onrender.com');
  assert.equal(isLoopbackOrEmulatorUrl('http://10.0.2.2:8000'), true);
  assert.equal(isLoopbackOrEmulatorUrl('http://localhost:8000'), true);
  assert.equal(isLoopbackOrEmulatorUrl('https://unitecare-backend.onrender.com'), false);
  assert.equal(resolveApiBaseUrl('http://10.0.2.2:8000'), 'https://unitecare-backend.onrender.com');
  assert.equal(
    resolveApiBaseUrl('https://unitecare-backend.onrender.com/'),
    'https://unitecare-backend.onrender.com'
  );
});

test('Mobile Auth: E.164 phone formatting and validation', () => {
  assert.equal(formatE164Phone('9876543210'), '+919876543210');
  assert.equal(formatE164Phone('09876543210'), '+919876543210');
  assert.equal(formatE164Phone('+91 98765-43210'), '+919876543210');
  assert.equal(formatE164Phone('+1 (555) 019-2831'), '+15550192831');

  assert.equal(isValidE164Phone('+919876543210'), true);
  assert.equal(isValidE164Phone('+15550192831'), true);
  assert.equal(isValidE164Phone('9876543210'), false);
  assert.equal(isValidE164Phone('+012345'), false);

  assert.equal(normalizeExplicitInternationalPhone('+91 98765-43210'), '+919876543210');
  assert.equal(isValidE164Phone(normalizeExplicitInternationalPhone('9876543210')), false);
});

test('Mobile Localization: Multilingual translations, parameter interpolation, and EN/HI/BN parity', () => {
  const enKeys = Object.keys(translations.en) as TranslationKey[];
  assert.ok(enKeys.length > 100);

  for (const loc of SUPPORTED_LOCALES) {
    for (const key of enKeys) {
      const value = translations[loc][key];
      assert.equal(typeof value, 'string', `Missing key ${key} for locale ${loc}`);
      assert.ok(value.trim().length > 0, `Empty translation ${key} for locale ${loc}`);
    }
  }

  setLocale('en');
  assert.equal(getLocale(), 'en');
  assert.equal(t('appName'), 'UniteCare Field Mobile');
  assert.equal(t('resendIn', { seconds: 25 }), 'Resend code in 25s');

  setLocale('hi');
  assert.equal(t('appName'), 'यूनाइटकेयर फील्ड मोबाइल');
  assert.equal(t('resendIn', { seconds: 30 }), '30s में पुनः भेजें');

  setLocale('bn');
  assert.equal(t('appName'), 'ইউনাইটকেয়ার ফিল্ড মোবাইল');
  assert.equal(t('resendIn', { seconds: 15 }), '15 সেকেন্ডে পুনরায় পাঠান');

  setLocale('en');
});

test('MobileAuthService: OTP login persists Android Bearer token in secure storage and hydrates session', async () => {
  const storage = new MemorySecureSessionStorage();
  const requests: Array<{ url: string; method: string; auth?: string; body?: unknown }> = [];

  const mockFetch: typeof fetch = async (input, init) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    const headers = (init?.headers ?? {}) as Record<string, string>;
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
    requests.push({ url, method, auth: headers.Authorization, body });

    if (url.endsWith('/api/v1/auth/otp/request')) {
      return new Response(
        JSON.stringify({
          status: 'ok',
          message: 'If eligible, OTP sent.',
          challenge_id: '11111111-1111-1111-1111-111111111111',
          resend_cooldown_seconds: 30,
          expires_in_seconds: 300,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (url.endsWith('/api/v1/auth/otp/login')) {
      assert.equal((body as Record<string, unknown>).client_type, 'android');
      return new Response(
        JSON.stringify({
          status: 'ok',
          user_id: '22222222-2222-2222-2222-222222222222',
          auth_method: 'otp',
          assurance_level: 'aal1',
          mfa_verified: false,
          is_restricted: false,
          roles: ['volunteer'],
          session: { session_id: '33333333-3333-3333-3333-333333333333', auth_method: 'otp' },
          access_token: 'android-secret-bearer-token',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }

    if (url.endsWith('/api/v1/auth/logout')) {
      return new Response(JSON.stringify({ status: 'ok', message: 'Logged out.' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }

    return new Response(JSON.stringify({ detail: 'Not found' }), {
      status: 404,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  const service = new MobileAuthService({
    baseUrl: 'https://api.unitecare.test',
    secureStorage: storage,
    fetchFn: mockFetch,
  });

  const challenge = await service.requestOtp('+91 98765 43210');
  assert.equal(challenge.challenge_id, '11111111-1111-1111-1111-111111111111');

  const loginRes = await service.loginWithOtp(challenge.challenge_id, '123456');
  assert.equal(loginRes.user_id, '22222222-2222-2222-2222-222222222222');
  assert.equal(await storage.getBearerToken(), 'android-secret-bearer-token');

  await service.logout();
  assert.equal(await storage.getBearerToken(), null);
  assert.equal(
    requests.find((r) => r.url.endsWith('/api/v1/auth/logout'))?.auth,
    'Bearer android-secret-bearer-token'
  );
});

test('MobileAuthService: classifies unapproved volunteer and blocked account errors accurately', async () => {
  const mockFetch: typeof fetch = async () =>
    new Response(
      JSON.stringify({
        detail: 'Volunteer membership has not been approved by an NGO administrator.',
      }),
      { status: 403, headers: { 'Content-Type': 'application/json' } }
    );

  const service = new MobileAuthService({
    baseUrl: 'https://api.unitecare.test',
    secureStorage: new MemorySecureSessionStorage(),
    fetchFn: mockFetch,
  });

  await assert.rejects(
    () => service.loginWithOtp('11111111-1111-1111-1111-111111111111', '654321'),
    (err: unknown) => {
      const classified = classifyAuthError(err);
      assert.equal(classified.category, 'volunteer_approval_required');
      assert.equal(classified.status, 403);
      return true;
    }
  );
});
