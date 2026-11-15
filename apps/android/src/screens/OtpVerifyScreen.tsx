/**
 * Mobile OTP Verification Screen
 */

import React, { useState } from 'react';
import { t } from '../localization/i18n';
import { MobileAuthService, type VerifyOtpResponse } from '../services/auth';
import { MobileButton, CountdownTimer } from '../components/MobileUI';

export interface OtpVerifyScreenProps {
  challengeId: string;
  phone: string;
  authService?: MobileAuthService;
  onSuccess: (response: VerifyOtpResponse) => void;
  onBack: () => void;
}

export function OtpVerifyScreen({
  challengeId,
  phone,
  authService,
  onSuccess,
  onBack,
}: OtpVerifyScreenProps) {
  const service = authService || new MobileAuthService();
  const [currentChallengeId, setCurrentChallengeId] = useState(challengeId);
  const [otpCode, setOtpCode] = useState('');
  const [resendAvailable, setResendAvailable] = useState(false);
  const [attemptsLeft, setAttemptsLeft] = useState(5);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleVerify = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setError(null);

    if (otpCode.length !== 6) {
      setError(t('invalidOtpError'));
      return;
    }

    setLoading(true);
    try {
      const res = await service.loginWithOtp(currentChallengeId, otpCode);
      onSuccess(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Verification failed.';
      setAttemptsLeft((prev) => Math.max(0, prev - 1));
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setError(null);
    setResendAvailable(false);
    try {
      const res = await service.requestOtp(phone);
      setCurrentChallengeId(res.challenge_id);
      setAttemptsLeft(5);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to resend code.';
      setError(msg);
      setResendAvailable(true);
    }
  };

  return (
    <div className="min-h-screen bg-[#0f172a] text-slate-100 flex flex-col justify-between p-6 max-w-md mx-auto">
      <div className="pt-2">
        <button
          type="button"
          onClick={onBack}
          className="text-xs text-slate-400 hover:text-white"
        >
          ← Change phone number
        </button>
      </div>

      <div className="space-y-6 my-auto">
        <div className="text-center space-y-2">
          <h1 className="text-2xl font-bold text-white tracking-tight">{t('otpVerifyTitle')}</h1>
          <p className="text-xs text-slate-400 max-w-xs mx-auto leading-relaxed">
            {t('otpVerifySubtitle')}
          </p>
          <p className="text-xs font-semibold text-[#0d9488]">{phone}</p>
        </div>

        {error && (
          <div className="p-3.5 bg-rose-950/60 border border-rose-800 rounded-xl text-rose-300 text-xs">
            {error}
          </div>
        )}

        <div className="bg-slate-800/80 p-5 rounded-2xl border border-slate-700/60 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1.5 text-center">
              {t('otpPlaceholder')}
            </label>
            <input
              type="text"
              maxLength={6}
              autoFocus
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ''))}
              placeholder="••••••"
              className="w-full text-center text-2xl tracking-[0.5em] font-mono py-3 bg-slate-900 border border-slate-700 rounded-xl text-white focus:outline-none focus:ring-2 focus:ring-[#0d9488]"
            />
          </div>

          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Remaining attempts: {attemptsLeft}</span>
            {!resendAvailable ? (
              <CountdownTimer
                initialSeconds={30}
                onTimeout={() => setResendAvailable(true)}
                formatText={(sec) => t('resendIn', { seconds: sec })}
              />
            ) : (
              <button
                type="button"
                onClick={handleResend}
                className="text-xs font-semibold text-[#0d9488] hover:underline"
              >
                {t('resendNow')}
              </button>
            )}
          </div>

          <MobileButton
            label={t('verifyButton')}
            onPress={handleVerify}
            loading={loading}
            disabled={otpCode.length !== 6 || attemptsLeft <= 0}
          />
        </div>
      </div>

      <div className="text-center text-[11px] text-slate-500 py-4">
        Strict Constant-Time HMAC-SHA256 Challenge Verification
      </div>
    </div>
  );
}

