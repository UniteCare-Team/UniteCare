import React, { useState } from 'react';
import { MobileButton } from '../components/MobileUI';
import { getLocale, Locale, setLocale, t } from '../localization/i18n';
import {
  formatE164Phone,
  isValidE164Phone,
  MobileAuthService,
  SUPPORTED_COUNTRIES,
} from '../services/auth';

export interface OtpLoginScreenProps {
  authService?: MobileAuthService;
  purpose?: 'login' | 'registration';
  onBack?: () => void;
  onOtpRequested: (
    phone: string,
    challengeId: string,
    resendCooldownSeconds?: number,
    expiresInSeconds?: number
  ) => void;
}

export const OtpLoginScreen: React.FC<OtpLoginScreenProps> = ({
  authService,
  purpose = 'login',
  onBack,
  onOtpRequested,
}) => {
  const [countryCode, setCountryCode] = useState('+91');
  const [phoneInput, setPhoneInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [locale, setLocaleState] = useState<Locale>(getLocale());

  const service = authService || new MobileAuthService();

  const handleLanguageChange = (newLocale: Locale) => {
    setLocale(newLocale);
    setLocaleState(newLocale);
  };

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const formatted = formatE164Phone(phoneInput, countryCode);
    if (!isValidE164Phone(formatted)) {
      setError(t('invalidPhoneError'));
      return;
    }

    setLoading(true);
    try {
      const response = await service.requestOtp(formatted, purpose, locale);
      if (response.challenge_id) {
        onOtpRequested(
          formatted,
          response.challenge_id,
          response.resend_cooldown_seconds,
          response.expires_in_seconds
        );
      } else {
        setError(response.message || t('otpSentMessage'));
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t('networkError'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100">
      <div className="flex items-center justify-between mb-4">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="text-sm text-gray-500 hover:text-gray-800"
          >
            ← {t('backButton')}
          </button>
        ) : (
          <span />
        )}
        <div className="flex space-x-1.5">
          {(['en', 'hi', 'bn'] as Locale[]).map((loc) => (
            <button
              key={loc}
              type="button"
              onClick={() => handleLanguageChange(loc)}
              className={`px-2 py-1 text-xs rounded ${
                locale === loc ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-700'
              }`}
            >
              {loc.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      <h1 className="text-2xl font-bold text-gray-900 mb-2">
        {purpose === 'registration' ? t('registerPhoneTitle') : t('loginTitle')}
      </h1>
      <p className="text-xs text-gray-500 mb-5">{t('noEmailPasswordNote')}</p>

      <form onSubmit={handleRequestOtp} className="space-y-4">
        <div>
          <label
            htmlFor="country-code"
            className="block text-sm font-medium text-gray-700 mb-1"
          >
            {t('countryCodeLabel')}
          </label>
          <select
            id="country-code"
            value={countryCode}
            onChange={(e) => setCountryCode(e.target.value)}
            className="w-full px-3 py-2.5 border border-gray-300 rounded-lg bg-white text-sm"
            disabled={loading}
          >
            {SUPPORTED_COUNTRIES.map((c) => (
              <option key={c.code} value={c.code}>
                {c.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="phone-input"
            className="block text-sm font-medium text-gray-700 mb-1"
          >
            {t('phoneLabel')}
          </label>
          <div className="flex items-center border border-gray-300 rounded-lg overflow-hidden focus-within:ring-2 focus-within:ring-blue-500">
            <span className="px-3 py-3 bg-gray-50 text-gray-700 text-sm font-medium border-r border-gray-200">
              {countryCode}
            </span>
            <input
              id="phone-input"
              type="tel"
              inputMode="numeric"
              value={phoneInput}
              onChange={(e) => setPhoneInput(e.target.value)}
              placeholder={t('phonePlaceholder')}
              className="w-full px-3 py-3 text-base focus:outline-none"
              disabled={loading}
              autoComplete="tel-national"
            />
          </div>
        </div>

        {error && (
          <div role="alert" className="p-3 text-sm text-red-700 bg-red-50 rounded-lg">
            {error}
          </div>
        )}

        <MobileButton type="submit" loading={loading} variant="primary">
          {t('requestOtpButton')}
        </MobileButton>
      </form>
    </div>
  );
};
