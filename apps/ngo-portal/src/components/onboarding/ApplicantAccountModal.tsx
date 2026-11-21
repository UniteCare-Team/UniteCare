'use client';

import React, { useState } from 'react';
import { X, UserPlus, LogIn, CheckCircle2, AlertCircle, Loader2, ShieldCheck, Mail, Lock, Phone, User } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import {
  NETWORK_FAILURE_MESSAGE,
  SERVICE_UNAVAILABLE_MESSAGE,
  getSafeUserErrorMessage,
} from '@unitecare/api-client';

interface ApplicantAccountModalProps {
  isOpen: boolean;
  onClose: () => void;
  onAuthenticated: (email: string) => void;
  initialMode?: 'register' | 'login';
}

export function ApplicantAccountModal({
  isOpen,
  onClose,
  onAuthenticated,
  initialMode = 'register',
}: ApplicantAccountModalProps) {
  const { t } = useLanguage();
  const [mode, setMode] = useState<'register' | 'login'>(initialMode);

  // Form states
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('+91 ');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [verificationToken, setVerificationToken] = useState<string | null>(null);
  const [verificationMode, setVerificationMode] = useState<'email' | 'admin_approval' | null>(null);

  if (!isOpen) return null;

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);
    setSuccessMessage(null);
    setVerificationToken(null);
    setVerificationMode(null);

    if (!fullName.trim() || !email.trim() || !password) {
      setError(t.validation_error || 'Please fill in all required fields.');
      return;
    }

    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }

    if (password.length > 128) {
      setError('Password cannot exceed 128 characters.');
      return;
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.registerApplicant({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        phone: phoneNumber.trim() || undefined,
        password,
      });

      setVerificationMode(res.verification_mode ?? 'email');
      setSuccessMessage(
        res.message || 'Applicant registration successful! Please verify your email or sign in to continue.'
      );
      if (res.debug_raw_token) {
        setVerificationToken(res.debug_raw_token);
      }
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, 'Applicant registration failed. Please check your details and try again.'));
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);
    setSuccessMessage(null);

    if (!email.trim() || !password) {
      setError(t.validation_error || 'Please enter email and password.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.login({
        email: email.trim().toLowerCase(),
        password,
      });

      if (res.status === 'authenticated') {
        onAuthenticated(email);
        onClose();
      } else {
        setError('MFA challenge required. Please log in through the primary login portal.');
      }
    } catch (err: any) {
      const errCode = err?.code;
      const status = err?.status ?? err?.statusCode;
      if (
        err?.isUpstreamChallenge ||
        errCode === 'UPSTREAM_CHALLENGE' ||
        errCode === 'INVALID_RESPONSE' ||
        errCode === 'SERVICE_UNAVAILABLE' ||
        errCode === 'TIMEOUT' ||
        (typeof status === 'number' && status >= 500)
      ) {
        setError(SERVICE_UNAVAILABLE_MESSAGE);
      } else if (errCode === 'NETWORK_ERROR' || err?.name === 'TypeError') {
        setError(NETWORK_FAILURE_MESSAGE);
      } else if (status === 401) {
        setError('Invalid email address or password. Please verify your credentials and try again.');
      } else {
        setError(getSafeUserErrorMessage(err, 'Sign in failed. Please try again.'));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleAutoVerify = async () => {
    if (!verificationToken) return;
    setLoading(true);
    setError(null);
    try {
      await apiClient.verifyApplicantEmail({ token: verificationToken });
      setSuccessMessage('Email verified successfully! Signing you in...');
      // Automatically attempt login
      try {
        await apiClient.login({ email: email.trim().toLowerCase(), password });
        onAuthenticated(email);
        setTimeout(() => onClose(), 800);
      } catch {
        setMode('login');
        setVerificationToken(null);
      }
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, 'Email verification failed.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-sm animate-fade-in">
      <div className="relative w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
        {/* Header */}
        <div className="bg-slate-900 px-6 py-5 text-white flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-teal-600 flex items-center justify-center text-white shadow-md">
              <ShieldCheck className="w-6 h-6" />
            </div>
            <div>
              <h3 className="font-bold text-lg text-white">
                {mode === 'register' ? ((t as any).applicant_account_title || 'Applicant Account Setup') : (t.sign_in || 'Sign In')}
              </h3>
              <p className="text-xs text-slate-400">
                {(t as any).applicant_account_desc || 'Establish an authorized applicant account to save and track your NGO onboarding.'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
            aria-label="Close modal"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab switcher */}
        <div className="flex border-b border-slate-200 bg-slate-50 text-sm font-semibold">
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setError(null);
              setSuccessMessage(null);
            }}
            className={`flex-1 py-3 px-4 text-center border-b-2 flex items-center justify-center gap-2 transition-colors ${
              mode === 'register'
                ? 'border-teal-600 text-teal-700 bg-white'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            <UserPlus className="w-4 h-4" />
            <span>{(t as any).register_applicant_title || 'New Applicant Account'}</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setError(null);
              setSuccessMessage(null);
            }}
            className={`flex-1 py-3 px-4 text-center border-b-2 flex items-center justify-center gap-2 transition-colors ${
              mode === 'login'
                ? 'border-teal-600 text-teal-700 bg-white'
                : 'border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            <LogIn className="w-4 h-4" />
            <span>{t.sign_in || 'Sign In'}</span>
          </button>
        </div>

        <div className="p-6">
          {error && (
            <div className="mb-4 p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div>{error}</div>
            </div>
          )}

          {successMessage && (
            <div className="mb-4 p-3.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs">
              <div className="flex items-start gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <div className="font-medium">{successMessage}</div>
              </div>
              {verificationMode === 'admin_approval' && !verificationToken && (
                <div className="mt-3 pt-3 border-t border-emerald-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <span className="text-[11px] text-emerald-700">
                    Once a Platform Administrator verifies your applicant account, sign in to continue your NGO application.
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setMode('login');
                      setError(null);
                      setSuccessMessage(null);
                      setVerificationMode(null);
                    }}
                    className="px-3 py-1 bg-emerald-700 hover:bg-emerald-800 text-white rounded text-xs font-semibold shadow-sm transition-colors shrink-0"
                  >
                    Switch to Sign In
                  </button>
                </div>
              )}
              {verificationToken && (
                <div className="mt-3 pt-3 border-t border-emerald-200 flex flex-col sm:flex-row items-center justify-between gap-2">
                  <span className="text-[11px] text-emerald-700">Test token detected in development mode.</span>
                  <button
                    type="button"
                    onClick={handleAutoVerify}
                    disabled={loading}
                    className="px-3 py-1 bg-emerald-700 hover:bg-emerald-800 text-white rounded text-xs font-semibold shadow-sm transition-colors"
                  >
                    Verify Instantly & Continue
                  </button>
                </div>
              )}
            </div>
          )}

          {mode === 'register' ? (
            <form onSubmit={handleRegister} className="space-y-4">
              <div>
                <label
                  htmlFor="applicant-full-name"
                  className="block text-xs font-semibold text-slate-700 mb-1"
                >
                  {(t as any).full_name || 'Full Name'} <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    id="applicant-full-name"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Rohit Sharma"
                    required
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {(t as any).email || 'Email Address'} <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="applicant@example-ngo.org"
                    required
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {(t as any).phone || 'Mobile Phone'} <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="tel"
                    value={phoneNumber}
                    onChange={(e) => setPhoneNumber(e.target.value)}
                    placeholder="+91 98300 00000"
                    required
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {(t as any).password || 'Password'} <span className="text-rose-500">*</span>
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Minimum 8 characters"
                      required
                      minLength={8}
                      maxLength={128}
                      className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                    />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">At least 8 characters</p>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Confirm Password <span className="text-rose-500">*</span>
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Re-enter password"
                      required
                      minLength={8}
                      maxLength={128}
                      className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                    />
                  </div>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full mt-2 py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm rounded-lg shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-50 flex items-center justify-center gap-2 transition-colors"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>{t.loading || 'Creating account...'}</span>
                  </>
                ) : (
                  <>
                    <UserPlus className="w-4 h-4" />
                    <span>Create Applicant Account</span>
                  </>
                )}
              </button>
            </form>
          ) : (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {(t as any).email || 'Email Address'} <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="applicant@example-ngo.org"
                    required
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {(t as any).password || 'Password'} <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    required
                    className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-teal-500"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full mt-2 py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm rounded-lg shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 disabled:opacity-50 flex items-center justify-center gap-2 transition-colors"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>{t.loading || 'Authenticating...'}</span>
                  </>
                ) : (
                  <>
                    <LogIn className="w-4 h-4" />
                    <span>{t.sign_in || 'Sign In to Onboarding'}</span>
                  </>
                )}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
