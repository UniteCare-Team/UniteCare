"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ShieldCheck,
  ShieldAlert,
  Key,
  User,
  Mail,
  Lock,
  Eye,
  EyeOff,
  CheckCircle2,
  AlertTriangle,
  QrCode,
  Copy,
  Download,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import { adminApiClient } from "@/lib/admin-api";
import { useAdminAuth } from "@/lib/admin-auth-context";

export default function PlatformAdminBootstrapPage() {
  const router = useRouter();
  const { session, isPlatformAdmin, refreshSession } = useAdminAuth();

  const [loadingStatus, setLoadingStatus] = useState(true);
  const [bootstrapAvailable, setBootstrapAvailable] = useState<boolean | null>(null);
  const [bootstrapReason, setBootstrapReason] = useState<string | null>(null);

  // Setup Step: 1 = Admin details, 2 = TOTP Enrollment, 3 = Recovery Codes Backup
  const [step, setStep] = useState<1 | 2 | 3>(1);

  // Form inputs
  const [bootstrapSecret, setBootstrapSecret] = useState("");
  const [showSecret, setShowSecret] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // MFA Enrollment State
  const [enrollmentToken, setEnrollmentToken] = useState("");
  const [totpUri, setTotpUri] = useState("");
  const [totpSecretKey, setTotpSecretKey] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);

  // Action status
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedCodes, setCopiedCodes] = useState(false);

  // Probe bootstrap status on mount
  useEffect(() => {
    async function checkStatus() {
      setLoadingStatus(true);
      setError(null);
      try {
        const res = await adminApiClient.auth.getBootstrapStatus();
        setBootstrapAvailable(res.bootstrap_available);
        setBootstrapReason(res.reason || null);
      } catch (err: any) {
        setBootstrapAvailable(false);
        setBootstrapReason("service_unavailable");
      } finally {
        setLoadingStatus(false);
      }
    }
    checkStatus();
  }, []);

  // Password validation checks
  const hasMinLength = password.length >= 10;
  const hasUpper = /[A-Z]/.test(password);
  const hasLower = /[a-z]/.test(password);
  const hasDigit = /[0-9]/.test(password);
  const isPasswordValid = hasMinLength && hasUpper && hasLower && hasDigit;

  // Step 1: Submit Bootstrap Credentials
  const handleBootstrapSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!bootstrapSecret.trim()) {
      setError("Please provide the deployment bootstrap secret.");
      return;
    }
    if (!fullName.trim()) {
      setError("Please provide the administrator's full name.");
      return;
    }
    if (!email.trim() || !email.includes("@")) {
      setError("Please enter a valid official email address.");
      return;
    }
    if (!isPasswordValid) {
      setError("Password must be at least 10 characters long and contain uppercase, lowercase, and numeric characters.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await adminApiClient.auth.bootstrapPlatformAdmin({
        bootstrap_secret: bootstrapSecret.trim(),
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        password,
      });

      setEnrollmentToken(res.enrollment_token);
      setTotpUri(res.totp_uri);

      // Extract raw secret from URI if present
      try {
        const url = new URL(res.totp_uri);
        const secretParam = url.searchParams.get("secret");
        if (secretParam) setTotpSecretKey(secretParam);
      } catch {
        // fallback
      }

      setStep(2);
    } catch (err: any) {
      setError(err?.detail || err?.message || "Failed to bootstrap Platform Administrator. Verify the secret and try again.");
    } finally {
      setSubmitting(false);
    }
  };

  // Step 2: Confirm MFA Enrollment
  const handleMfaConfirmSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (totpCode.trim().length !== 6) {
      setError("Please enter the 6-digit TOTP verification code from your authenticator app.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await adminApiClient.auth.confirmMfaEnrollment({
        enrollment_token: enrollmentToken,
        totp_code: totpCode.trim(),
      });

      if (res.recovery_codes && res.recovery_codes.length > 0) {
        setRecoveryCodes(res.recovery_codes);
      }
      setStep(3);
    } catch (err: any) {
      setError(err?.detail || err?.message || "MFA code verification failed. Ensure your authenticator clock is accurate.");
    } finally {
      setSubmitting(false);
    }
  };

  // Copy recovery codes
  const handleCopyCodes = () => {
    if (!recoveryCodes.length) return;
    navigator.clipboard.writeText(recoveryCodes.join("\n"));
    setCopiedCodes(true);
    setTimeout(() => setCopiedCodes(false), 2500);
  };

  // Download recovery codes
  const handleDownloadCodes = () => {
    if (!recoveryCodes.length) return;
    const blob = new Blob(
      [
        `UNITECARE PLATFORM ADMINISTRATOR EMERGENCY RECOVERY CODES\n` +
        `Account: ${email}\n` +
        `Generated: ${new Date().toISOString()}\n\n` +
        `Each recovery code can only be used once for emergency AAL2 authentication.\n\n` +
        recoveryCodes.map((code, idx) => `[${idx + 1}] ${code}`).join("\n") +
        `\n\nStore this file in a secure, encrypted offline location.`
      ],
      { type: "text/plain;charset=utf-8" }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `unitecare-admin-recovery-codes-${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Loading status
  if (loadingStatus) {
    return (
      <div className="min-h-screen bg-slate-900 flex flex-col items-center justify-center p-4">
        <div className="w-12 h-12 rounded-xl bg-violet-600/20 border border-violet-500/30 flex items-center justify-center mb-4 animate-pulse">
          <ShieldCheck className="w-6 h-6 text-violet-400" />
        </div>
        <p className="text-white text-sm font-semibold tracking-wide">Checking Platform Deployment State</p>
        <div className="mt-4 flex items-center gap-2 text-violet-400 text-xs font-medium">
          <RefreshCw className="w-3.5 h-3.5 animate-spin" />
          <span>Validating administrator records...</span>
        </div>
      </div>
    );
  }

  // Administrator Already Exists: Setup Permanently Disabled
  if (bootstrapAvailable === false && bootstrapReason === "administrator_already_exists") {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-4">
        <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8 text-center shadow-2xl">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center mb-4">
            <ShieldAlert className="w-8 h-8 text-amber-400" />
          </div>
          <span className="text-[11px] font-bold text-amber-400 uppercase tracking-widest bg-amber-500/10 px-2.5 py-1 rounded-full">
            Setup Locked
          </span>
          <h1 className="text-xl font-bold text-white mt-3">Platform Administrator Initialized</h1>
          <p className="text-xs text-slate-300 mt-2 leading-relaxed">
            The initial Platform Administrator account has already been established. First-time setup is permanently disabled to prevent unauthorized account creation.
          </p>
          <div className="mt-6">
            <Link
              href="/login"
              className="inline-flex items-center justify-center gap-2 w-full py-2.5 px-4 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold shadow-lg shadow-violet-600/20 transition-all"
            >
              <span>Proceed to Administrator Login</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        </div>
      </div>
    );
  }

  // Bootstrap Secret Not Configured in Environment
  if (bootstrapAvailable === false && bootstrapReason === "bootstrap_secret_not_configured") {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center p-4">
        <div className="max-w-md w-full bg-slate-900 border border-amber-500/30 rounded-2xl p-6 sm:p-8 text-center shadow-2xl">
          <div className="w-14 h-14 mx-auto rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center mb-4">
            <AlertTriangle className="w-8 h-8 text-amber-400" />
          </div>
          <span className="text-[11px] font-bold text-amber-400 uppercase tracking-widest bg-amber-500/10 px-2.5 py-1 rounded-full">
            Configuration Required
          </span>
          <h1 className="text-xl font-bold text-white mt-3">Bootstrap Secret Required</h1>
          <p className="text-xs text-slate-300 mt-2 leading-relaxed">
            No Platform Administrator exists. To establish the initial administrator securely, configure the deployment secret environment variable on Render:
          </p>
          <div className="mt-4 p-3 bg-slate-950 rounded-xl border border-slate-800 text-left font-mono text-[11px] text-violet-400">
            <code>UNITECARE_BOOTSTRAP_SECRET=&lt;strong-32-char-secret&gt;</code>
          </div>
          <p className="text-[11px] text-slate-400 mt-3">
            Internal administration pages remain strictly locked until the initial administrator is created.
          </p>
          <div className="mt-6">
            <Link
              href="/login"
              className="inline-flex items-center justify-center gap-2 w-full py-2.5 px-4 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold transition-colors"
            >
              <span>Back to Login</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center items-center p-4 sm:p-6 text-slate-100">
      <div className="max-w-xl w-full bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="p-6 sm:p-8 border-b border-slate-800 bg-gradient-to-br from-slate-900 to-slate-850">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-violet-600/20 border border-violet-500/30 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-violet-400" />
            </div>
            <div>
              <span className="text-[10px] font-bold text-violet-400 uppercase tracking-widest">
                Initial Deployment
              </span>
              <h1 className="text-lg font-bold text-white">Platform Administrator First-Time Setup</h1>
            </div>
          </div>

          {/* Stepper indicator */}
          <div className="grid grid-cols-3 gap-2 mt-6">
            <div className={`h-1.5 rounded-full transition-colors ${step >= 1 ? "bg-violet-500" : "bg-slate-800"}`} />
            <div className={`h-1.5 rounded-full transition-colors ${step >= 2 ? "bg-violet-500" : "bg-slate-800"}`} />
            <div className={`h-1.5 rounded-full transition-colors ${step >= 3 ? "bg-violet-500" : "bg-slate-800"}`} />
          </div>
          <div className="flex justify-between text-[11px] text-slate-400 mt-2 font-medium">
            <span className={step === 1 ? "text-violet-400 font-semibold" : ""}>1. Credentials</span>
            <span className={step === 2 ? "text-violet-400 font-semibold" : ""}>2. TOTP MFA</span>
            <span className={step === 3 ? "text-violet-400 font-semibold" : ""}>3. Recovery Codes</span>
          </div>
        </div>

        {/* Form Body */}
        <div className="p-6 sm:p-8">
          {error && (
            <div className="mb-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-start gap-3 text-rose-300 text-xs">
              <ShieldAlert className="w-4 h-4 flex-shrink-0 mt-0.5 text-rose-400" />
              <span>{error}</span>
            </div>
          )}

          {/* STEP 1: INITIAL CREDENTIALS */}
          {step === 1 && (
            <form onSubmit={handleBootstrapSubmit} className="space-y-4">
              <p className="text-xs text-slate-300 leading-relaxed">
                Establish the root Platform Administrator account. This bootstrap operation is atomic, one-time only, and protected by your secure backend secret.
              </p>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Bootstrap Secret (Server Environment)
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                    <Key className="w-4 h-4" />
                  </div>
                  <input
                    type={showSecret ? "text" : "password"}
                    value={bootstrapSecret}
                    onChange={(e) => setBootstrapSecret(e.target.value)}
                    placeholder="Enter UNITECARE_BOOTSTRAP_SECRET"
                    required
                    className="w-full pl-9 pr-10 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowSecret(!showSecret)}
                    className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-white"
                  >
                    {showSecret ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Administrator Full Name
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                    <User className="w-4 h-4" />
                  </div>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Chief Technical Administrator"
                    required
                    className="w-full pl-9 pr-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Official Email Address
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                    <Mail className="w-4 h-4" />
                  </div>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="platform.admin@unitecare.gov.in"
                    required
                    className="w-full pl-9 pr-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Master Password
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                    <Lock className="w-4 h-4" />
                  </div>
                  <input
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••••"
                    required
                    className="w-full pl-9 pr-10 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-white"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>

                {/* Password strength checklist */}
                <div className="grid grid-cols-2 gap-1.5 mt-2 text-[10px]">
                  <span className={`flex items-center gap-1 ${hasMinLength ? "text-emerald-400" : "text-slate-500"}`}>
                    <CheckCircle2 className="w-3 h-3" /> Minimum 10 characters
                  </span>
                  <span className={`flex items-center gap-1 ${hasUpper ? "text-emerald-400" : "text-slate-500"}`}>
                    <CheckCircle2 className="w-3 h-3" /> Uppercase letter (A-Z)
                  </span>
                  <span className={`flex items-center gap-1 ${hasLower ? "text-emerald-400" : "text-slate-500"}`}>
                    <CheckCircle2 className="w-3 h-3" /> Lowercase letter (a-z)
                  </span>
                  <span className={`flex items-center gap-1 ${hasDigit ? "text-emerald-400" : "text-slate-500"}`}>
                    <CheckCircle2 className="w-3 h-3" /> Number digit (0-9)
                  </span>
                </div>
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={submitting || !isPasswordValid}
                  className="w-full py-2.5 px-4 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-white text-xs font-semibold shadow-lg shadow-violet-600/20 transition-all flex items-center justify-center gap-2"
                >
                  {submitting ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Creating Initial Administrator...</span>
                    </>
                  ) : (
                    <>
                      <span>Establish Administrator & Continue</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </div>

              <div className="text-center pt-2">
                <Link href="/login" className="text-xs text-slate-400 hover:text-white">
                  Cancel and return to Login
                </Link>
              </div>
            </form>
          )}

          {/* STEP 2: TOTP MFA ENROLLMENT */}
          {step === 2 && (
            <form onSubmit={handleMfaConfirmSubmit} className="space-y-4">
              <div className="p-3 bg-violet-500/10 border border-violet-500/20 rounded-xl text-violet-300 text-xs">
                Account created successfully. Mandatory Two-Factor Authentication (AAL2) must now be enrolled.
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">
                Add this account to your authenticator app (Google Authenticator, Microsoft Authenticator, 1Password, or Authy).
              </p>

              {/* Manual secret display */}
              {totpSecretKey && (
                <div className="p-3 bg-slate-950 rounded-xl border border-slate-800">
                  <p className="text-[10px] text-slate-400 font-semibold uppercase tracking-wider mb-1">
                    Authenticator Key (Manual Entry)
                  </p>
                  <p className="font-mono text-xs text-violet-300 select-all tracking-wider break-all">
                    {totpSecretKey}
                  </p>
                </div>
              )}

              {/* Verification Code Input */}
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  6-Digit Verification Code
                </label>
                <input
                  type="text"
                  maxLength={6}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                  placeholder="123456"
                  required
                  autoFocus
                  className="w-full text-center tracking-widest text-lg font-mono py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-white placeholder-slate-600 focus:outline-none focus:ring-2 focus:ring-violet-500"
                />
              </div>

              <div className="pt-2">
                <button
                  type="submit"
                  disabled={submitting || totpCode.length !== 6}
                  className="w-full py-2.5 px-4 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-white text-xs font-semibold shadow-lg shadow-violet-600/20 transition-all flex items-center justify-center gap-2"
                >
                  {submitting ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Verifying TOTP Code...</span>
                    </>
                  ) : (
                    <>
                      <span>Confirm MFA Enrollment</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </div>
            </form>
          )}

          {/* STEP 3: RECOVERY CODES & COMPLETION */}
          {step === 3 && (
            <div className="space-y-4">
              <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-emerald-300 text-xs">
                Two-Factor Authentication enrolled successfully! Save your emergency backup recovery codes now.
              </div>

              <p className="text-xs text-slate-300 leading-relaxed">
                If you lose access to your authenticator device, each recovery code can be used once to access your account. These codes will <strong className="text-white">never be displayed again</strong>.
              </p>

              {/* Recovery code grid */}
              <div className="grid grid-cols-2 gap-2 p-3 bg-slate-950 rounded-xl border border-slate-800 font-mono text-xs text-slate-200">
                {recoveryCodes.map((code, idx) => (
                  <div key={idx} className="p-1.5 bg-slate-900 rounded border border-slate-800 text-center tracking-wide">
                    {code}
                  </div>
                ))}
              </div>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={handleCopyCodes}
                  className="flex-1 py-2 px-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold transition-colors flex items-center justify-center gap-1.5"
                >
                  <Copy className="w-3.5 h-3.5" />
                  <span>{copiedCodes ? "Copied to Clipboard!" : "Copy All Codes"}</span>
                </button>

                <button
                  type="button"
                  onClick={handleDownloadCodes}
                  className="flex-1 py-2 px-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-semibold transition-colors flex items-center justify-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download .txt</span>
                </button>
              </div>

              <div className="pt-4 border-t border-slate-800">
                <Link
                  href="/login"
                  className="w-full py-2.5 px-4 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold shadow-lg shadow-violet-600/20 transition-all flex items-center justify-center gap-2"
                >
                  <span>Proceed to Administrator Login</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}