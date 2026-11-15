import test from 'node:test';
import assert from 'node:assert/strict';
import { formatE164Phone, isValidE164Phone } from '../services/auth';
import { t, setLocale } from '../localization/i18n';

test('Mobile Auth: E.164 phone formatting and validation', () => {
  // Test adding default Indian country code
  assert.equal(formatE164Phone('9876543210'), '+919876543210');
  assert.equal(formatE164Phone('09876543210'), '+919876543210');
  assert.equal(formatE164Phone('+91 98765-43210'), '+919876543210');
  assert.equal(formatE164Phone('+1 (555) 019-2831'), '+15550192831');

  // Validity checks
  assert.equal(isValidE164Phone('+919876543210'), true);
  assert.equal(isValidE164Phone('+15550192831'), true);
  assert.equal(isValidE164Phone('9876543210'), false); // missing plus
  assert.equal(isValidE164Phone('+012345'), false); // invalid country code
});

test('Mobile Localization: Multilingual translations and parameter interpolation', () => {
  setLocale('en');
  assert.equal(t('appName'), 'UniteCare Field Mobile');
  assert.equal(t('resendIn', { seconds: 25 }), 'Resend code in 25s');

  setLocale('hi');
  assert.equal(t('appName'), 'यूनाइटकेयर फील्ड मोबाइल');
  assert.equal(t('resendIn', { seconds: 30 }), '30s में पुनः भेजें');

  setLocale('bn');
  assert.equal(t('appName'), 'ইউনাইটকেয়ার ফিল্ড মোবাইল');
  assert.equal(t('resendIn', { seconds: 15 }), '15 সেকেন্ডে পুনরায় পাঠান');
});

