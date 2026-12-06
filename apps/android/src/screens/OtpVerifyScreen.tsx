import React, { useRef, useState } from 'react';
import { CountdownTimer, MobileButton } from '../components/MobileUI';
import { getLocale, t } from '../localization/i18n';
import { MobileAuthService, OTPLoginResponse } from '../services/auth';

export interface OtpVerifyScreenProps {
  phone: string;
  challengeId: string;
  purpose?: 'login' | 'registration';
  resendCooldownSeconds?: number;
  authService?: MobileAuthService;
  onLoginSuccess?: (response: OTPLoginResponse) => void;
  onRegistrationOtpReady?: (challengeId: string, otpCode: string) => void;
  onBack: () => void;
}

export const OtpVerifyScreen: React.FC<OtpVerifyScreenProps> = ({
  phone,
  challengeId,
  purpose = 'login',
  resendCooldownSeconds = 30,
  authService,
  onLoginSuccess,
  onRegistrationOtpReady,
  onBack,
}) => {
  const [digits, setDigits] = useState<string[]>(['', '', '', '', '', '']);
  const [currentChallengeId, setCurrentChallengeId] = useState(challengeId);
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attemptsLeft, setAttemptsLeft] = useState<number | null>(5);
  const [cooldownActive, setCooldownActive] = useState(true);
  const [timerKey, setTimerKey] = useState(0);
  const inputRefs = useRef<Array<HTMLInputElement | null>>([]);

  const service = authService || new MobileAuthService();
  const otpCode = digits.join('');

  const handleDigitChange = (index: number, raw: string) => {
    const cleaned = raw.replace(/\D/g, '');
    if (cleaned.length > 1) {
      // Support paste across all 6 boxes
      const next = [...digits];
      for (let i = 0; i < 6; i++) {
        next[i] = cleaned[i] || '';
      }
      setDigits(next);
      const focusIdx = Math.min(cleaned.length, 5);
      inputRefs.current[focusIdx]?.focus();
      return;
    }

    const next = [...digits];
    next[index] = cleaned;
    setDigits(next);
    if (cleaned && index < 5) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handleKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !digits[index] && index > 0) {
      inputRefs.current[index - 1]?.focus();
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (otpCode.length !== 6) {
      return;
    }

    if (purpose === 'registration' && onRegistrationOtpReady) {
      onRegistrationOtpReady(currentChallengeId, otpCode);
      return;
    }

    setLoading(true);
    try {
      const response = await service.loginWithOtp(currentChallengeId, otpCode);
      onLoginSuccess?.(response);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : t('networkError');
      setError(msg);
      const match = msg.match(/(\d+)\s+attempts?\s+remaining/i);
      if (match) {
        setAttemptsLeft(Number(match[1]));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    if (cooldownActive) return;
    setResending(true);
    setError(null);
    try {
      const response = await service.requestOtp(phone, purpose, getLocale());
      if (response.challenge_id) {
        setCurrentChallengeId(response.challenge_id);
        setDigits(['', '', '', '', '', '']);
        setAttemptsLeft(5);
        setCooldownActive(true);
        setTimerKey((k) => k + 1);
        inputRefs.current[0]?.focus();
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t('networkError'));
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100">
      <button
        type="button"
        onClick={onBack}
        className="text-sm text-gray-500 hover:text-gray-800 mb-4"
      >
        ← {t('changePhoneButton')}
      </button>

      <h1 className="text-2xl font-bold text-gray-900 mb-2">{t('verifyTitle')}</h1>
      <p className="text-sm text-gray-600 mb-6">{t('verifySubtitle', { phone })}</p>

      <form onSubmit={handleVerify} className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">
            {t('otpLabel')}
          </label>
          <div className="grid grid-cols-6 gap-2" role="group" aria-label={t('otpLabel')}>
            {digits.map((digit, idx) => (
              <input
                key={idx}
                ref={(el) => {
                  inputRefs.current[idx] = el;
                }}
                type="text"
                inputMode="numeric"
                autoComplete={idx === 0 ? 'one-time-code' : 'off'}
                aria-label={`${t('otpLabel')} ${idx + 1}`}
                maxLength={6}
                value={digit}
                onChange={(e) => handleDigitChange(idx, e.target.value)}
                onKeyDown={(e) => handleKeyDown(idx, e)}
                disabled={loading}
                className="w-full h-12 text-center text-xl font-bold border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            ))}
          </div>
          {attemptsLeft !== null && purpose === 'login' && (
            <p className="mt-2 text-xs text-gray-500">
              {t('attemptsRemaining', { count: attemptsLeft })}
            </p>
          )}
        </div>

        {error && (
          <div role="alert" className="p-3 text-sm text-red-700 bg-red-50 rounded-lg">
            {error}
          </div>
        )}

        <MobileButton
          type="submit"
          loading={loading}
          disabled={otpCode.length !== 6}
          variant="primary"
        >
          {t('verifyButton')}
        </MobileButton>
      </form>

      <div className="mt-6 text-center">
        {cooldownActive ? (
          <CountdownTimer
            key={timerKey}
            initialSeconds={resendCooldownSeconds}
            onComplete={() => setCooldownActive(false)}
            formatText={(sec) => t('resendCountdown', { seconds: sec })}
          />
        ) : (
          <button
            type="button"
            onClick={handleResend}
            disabled={resending}
            className="text-sm font-medium text-blue-600 hover:text-blue-800 disabled:opacity-50"
          >
            {t('resendOtpButton')}
          </button>
        )}
      </div>
    </div>
  );
};
