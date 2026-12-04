"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ShieldCheck,
  ShieldAlert,
  Mail,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  RefreshCw,
  Sparkles,
  AlertCircle,
  Globe,
} from "lucide-react";
import { getSafeUserErrorMessage, type Locale } from "@unitecare/api-client";
import { adminApiClient } from "@/lib/admin-api";
import { useAdminAuth } from "@/lib/admin-auth-context";
import { useLanguage } from "@/context/LanguageContext";

export default function PlatformAdminLoginPage() {
  const router = useRouter();
  const { session, isPlatformAdmin, isLoading, bootstrapAvailable, bootstrapReason } = useAdminAuth();
  const { locale, setLocale, t } = useLanguage();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [returnUrl, setReturnUrl] = useState<string>("/admin/lifecycle/overview");

  // Read query params safely on client
  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const ret = params.get("returnUrl");
      if (ret && ret.startsWith("/") && !ret.startsWith("//")) {
        setReturnUrl(ret);
      }
      const reason = params.get("reason");
      if (reason === "expired") {
        setInfoMessage("Your administrator session has expired. Please authenticate with credentials to continue.");
      } else if (reason === "logged_out") {
        setInfoMessage("You have been signed out successfully.");
      }
    }
  }, []);

  // Redirect if already authenticated as Platform Admin
  useEffect(() => {
    if (!isLoading && session && isPlatformAdmin) {
      router.replace(returnUrl);
    }
  }, [isLoading, session, isPlatformAdmin, returnUrl, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMessage(null);

    if (!email || !password) {
      setError("Please provide both email address and password.");
      return;
    }

    setLoading(true);
    try {
      const res = await adminApiClient.auth.login({
        email: email.trim().toLowerCase(),
        password,
        scope: { scope_type: "platform" },
      });

      if (res.status === "mfa_required" || res.mfa_required) {
        if (res.challenge_token) {
          // Normal MFA login challenge handoff
          const target = `/mfa?token=${encodeURIComponent(res.challenge_token)}&returnUrl=${encodeURIComponent(returnUrl)}`;
          router.push(target);
          return;
        } else if (res.enrollment_token) {
          // First-time enrollment challenge handoff
          const target = `/mfa?enrollment_token=${encodeURIComponent(res.enrollment_token)}&totp_uri=${encodeURIComponent(res.totp_uri || "")}&returnUrl=${encodeURIComponent(returnUrl)}`;
          router.push(target);
          return;
        }
      }

      if (res.status === "authenticated" || !res.mfa_required) {
        router.push(returnUrl);
      }
    } catch (err: any) {
      const status = err?.status || err?.statusCode;
      if (status === 401) {
        setError("Invalid administrator email or password.");
      } else if (status === 403) {
        setError(
          getSafeUserErrorMessage(
            err,
            "Account access denied or suspended. Only authorized Platform Administrators may sign in."
          )
        );
      } else if (status === 429) {
        setError("Too many login attempts. Please wait 15 minutes before trying again.");
      } else {
        setError(
          getSafeUserErrorMessage(
            err,
            "Failed to authenticate with platform backend. Verify server connectivity."
          )
        );
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center items-center p-4 sm:p-6 text-slate-100">
      <div className="max-w-md w-full">
        {/* Top-right compact language switcher */}
        <div className="flex justify-end mb-4">
          <div
            role="group"
            aria-label={t.language}
            className="inline-flex items-center gap-0.5 p-0.5 bg-slate-900 rounded-lg border border-slate-800 text-[11px]"
          >
            <span className="px-1.5 text-slate-400" aria-hidden="true">
              <Globe className="w-3 h-3" />
            </span>
            {(["en", "hi", "bn"] as Locale[]).map((lang) => (
              <button
                key={lang}
                type="button"
                aria-pressed={locale === lang}
                onClick={() => setLocale(lang)}
                className={
                  locale === lang
                    ? "px-2 py-0.5 rounded font-semibold uppercase bg-violet-600 text-white shadow-sm"
                    : "px-2 py-0.5 rounded font-semibold uppercase text-slate-400 hover:text-white transition-colors"
                }
              >
                {lang}
              </button>
            ))}
          </div>
        </div>

        {/* Brand Header */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-violet-600/20 border border-violet-500/30 shadow-inner mb-4">
            <ShieldCheck className="w-8 h-8 text-violet-400" />
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight">{t.platform_name}</h1>
          <p className="text-xs font-semibold text-violet-400 uppercase tracking-widest mt-1">
            {locale === "en" ? "Platform Administration Gateway" : t.admin_portal_title}
          </p>
        </div>

        {/* First-time setup available notification banner */}
        {bootstrapAvailable === true && (
          <div className="mb-6 p-4 rounded-2xl bg-violet-950/60 border border-violet-500/40 shadow-lg shadow-violet-950/40">
            <div className="flex items-start gap-3">
              <Sparkles className="w-5 h-5 text-violet-400 flex-shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-bold text-white">First-Time Setup Required</p>
                <p className="text-[11px] text-slate-300 mt-0.5 leading-relaxed">
                  No Platform Administrator account has been initialized yet. Use the secure first-time setup wizard to establish credentials.
                </p>
                <div className="mt-3">
                  <Link
                    href="/setup"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold transition-colors shadow-md"
                  >
                    <span>Launch Initial Setup</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Secret not configured notification banner */}
        {bootstrapAvailable === false && bootstrapReason === "bootstrap_secret_not_configured" && (
          <div className="mb-6 p-4 rounded-2xl bg-amber-950/50 border border-amber-500/30 text-amber-200 text-xs flex items-start gap-3">
            <AlertCircle className="w-5 h-5 flex-shrink-0 text-amber-400 mt-0.5" />
            <div>
              <p className="font-bold text-white">Setup Configuration Required</p>
              <p className="text-[11px] text-amber-200/90 mt-0.5">
                No Platform Administrator exists. To enable initial bootstrap, configure <code className="font-mono text-white">UNITECARE_BOOTSTRAP_SECRET</code> in the backend environment.
              </p>
            </div>
          </div>
        )}

        {/* Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8 shadow-2xl">
          <div className="flex items-center justify-between pb-4 border-b border-slate-800 mb-6">
            <div>
              <h2 className="text-base font-bold text-white">
                {locale === "en" ? "Administrator Sign In" : t.admin_login}
              </h2>
              <p className="text-[11px] text-slate-400 mt-0.5">AAL2 Two-Factor Authentication Enforced</p>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
              HTTPS • Secure
            </span>
          </div>

          {infoMessage && (
            <div className="mb-5 p-3 rounded-xl bg-violet-500/10 border border-violet-500/20 text-violet-300 text-xs">
              {infoMessage}
            </div>
          )}

          {error && (
            <div className="mb-5 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-start gap-2.5">
              <ShieldAlert className="w-4 h-4 flex-shrink-0 text-rose-400 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                {locale === "en" ? "Administrator Email / ID" : t.email}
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
                  autoFocus
                  className="w-full pl-9 pr-3 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-violet-500"
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block text-xs font-semibold text-slate-300">
                  {t.password}
                </label>
              </div>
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
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div className="pt-2">
              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 px-4 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-white text-xs font-semibold shadow-lg shadow-violet-600/20 transition-all flex items-center justify-center gap-2"
              >
                {loading ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>{locale === "en" ? "Validating Credentials..." : t.loading}</span>
                  </>
                ) : (
                  <>
                    <span>{locale === "en" ? "Authenticate with Credentials" : t.sign_in}</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </div>
          </form>
        </div>

        {/* Security Notice Footer */}
        <p className="text-center text-[11px] text-slate-500 mt-6">
          Privileged system access. All administrative actions and authentication attempts are cryptographically audited.
        </p>
      </div>
    </div>
  );
}
