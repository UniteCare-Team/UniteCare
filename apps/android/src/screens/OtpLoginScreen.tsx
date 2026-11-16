/**
 * Mobile OTP Login Screen
 */

import React, { useState } from 'react';
import { t, setLocale, getLocale, type SupportedLocale } from '../localization/i18n';
import { MobileAuthService, formatE164Phone, isValidE164Phone } from '../services/auth';
import { MobileButton } from '../components/MobileUI';

export interface OtpLoginScreenProps {
  authService?: MobileAuthService;
  onOtpSent: (challengeId: string, phone: string) => void;
}

export function OtpLoginScreen({ authService, onOtpSent }: OtpLoginScreenProps) {
  const service = authService || new MobileAuthService();
  const [phoneNumber, setPhoneNumber] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [, setRerender] = useState({});

  const handleLanguageChange = (loc: SupportedLocale) => {
    setLocale(loc);
    setRerender({});
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setError(null);

    const formatted = formatE164Phone(phoneNumber);
    if (!isValidE164Phone(formatted)) {
      setError(t('invalidPhoneError'));
      return;
    }

    setLoading(true);
    try {
      const res = await service.requestOtp(formatted);
      onOtpSent(res.challenge_id, formatted);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to transmit OTP.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0f172a] text-slate-100 flex flex-col justify-between p-6 max-w-md mx-auto">
      {/* Top Locale Picker */}
      <div className="flex justify-end space-x-2 pt-2">
        {(['en', 'hi', 'bn'] as const).map((l) => (
          <button
            key={l}
            type="button"
            onClick={() => handleLanguageChange(l)}
            className={`px-2.5 py-1 rounded text-xs font-semibold ${
              getLocale() === l ? 'bg-[#0d9488] text-white' : 'bg-slate-800 text-slate-400'
            }`}
          >
            {l.toUpperCase()}
          </button>
        ))}
      </div>

      {/* Main Content */}
      <div className="space-y-6 my-auto">
        <div className="text-center space-y-2">
          <div className="w-14 h-14 rounded-2xl bg-[#0d9488] flex items-center justify-center mx-auto text-white font-bold text-xl shadow-lg">
            UC
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">{t('loginTitle')}</h1>
          <p className="text-xs text-slate-400 max-w-xs mx-auto leading-relaxed">
            {t('loginSubtitle')}
          </p>
        </div>

        {error && (
          <div className="p-3.5 bg-rose-950/60 border border-rose-800 rounded-xl text-rose-300 text-xs">
            {error}
          </div>
        )}

        <div className="bg-slate-800/80 p-5 rounded-2xl border border-slate-700/60 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1.5">
              {t('phoneLabel')}
            </label>
            <input
              type="tel"
              placeholder={t('phonePlaceholder')}
              value={phoneNumber}
              onChange={(e) => setPhoneNumber(e.target.value)}
              className="w-full px-4 py-3 bg-slate-900 border border-slate-700 rounded-xl text-white text-sm focus:outline-none focus:ring-2 focus:ring-[#0d9488]"
            />
          </div>

          <MobileButton
            label={t('requestOtpButton')}
            onPress={handleSubmit}
            loading={loading}
            disabled={!phoneNumber.trim()}
          />
        </div>
      </div>

      <div className="text-center text-[11px] text-slate-500 py-4">
        Protected by UniteCare WP5 Cryptographic Session Framework
      </div>
    </div>
  );
}

