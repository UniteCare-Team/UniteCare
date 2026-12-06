"use client";

import React, { createContext, useContext, useState, useEffect, useMemo, useCallback } from "react";
import * as ApiClientModule from "@unitecare/api-client";

export type Locale = "en" | "hi" | "bn";

// Default standard translations dictionary for standalone reliability
const defaultTranslations = {
  platform_name: "UniteCare",
  loading: "Loading, please wait...",
  empty_state: "No records found.",
  error_state: "An unexpected error occurred. Please try again.",
  validation_error: "Please correct the highlighted errors.",
  session_expired: "Your session has expired. Please log in again to continue.",
  unauthorized: "Please sign in to access this page.",
  forbidden: "You do not have permission to view or manage this resource.",
  network_failure: "Network error: Unable to reach the UniteCare server.",
  login_title: "Sign in to UniteCare",
  ngo_login: "NGO Administrator Login",
  email: "Email Address",
  password: "Password",
  sign_in: "Sign In",
  forgot_password: "Forgot Password?",
  reset_password: "Reset Password",
  reset_password_instructions: "Enter your registered email address to receive password reset instructions.",
  send_reset_link: "Send Reset Link",
  new_password: "New Password",
  confirm_password: "Confirm Password",
  set_password: "Set Password",
  register_title: "NGO Onboarding & Self-Registration",
  register_subtitle: "Register your non-profit organization on the UniteCare platform",
  application_tracking: "NGO Application Tracking & Verification Status",
  save_draft: "Save Draft",
  resubmit: "Resubmit Application",
  address_line1: "Registered Address Line 1",
  postal_code: "Postal PIN Code",
  download: "Download",
  corrections_required_notice: "Corrections Requested by Reviewer",
  reviewer_comments: "Reviewer Comments",
  requested_changes: "Requested Changes",
  back: "Back",
  next: "Continue",
  submit: "Submit Application",
  saving: "Saving...",
  submitting: "Submitting...",
  status_draft: "Draft",
  status_submitted: "Submitted",
  status_under_review: "Under Review",
  status_correction_requested: "Correction Requested",
  status_approved: "Approved & Verified",
  status_rejected: "Rejected",
  status_withdrawn: "Withdrawn",
};

export function getTranslation(locale: Locale = "en"): Record<string, string> {
  const upstreamFn = (ApiClientModule as any).getTranslation;
  if (typeof upstreamFn === "function") {
    try {
      const upstream = upstreamFn(locale);
      if (upstream && typeof upstream === "object") {
        return { ...defaultTranslations, ...upstream };
      }
    } catch {
      // Fallback to default
    }
  }
  return defaultTranslations;
}

interface LanguageContextType {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  language: Locale;
  setLanguage: (locale: Locale) => void;
  t: Record<string, string>;
}

const LanguageContext = createContext<LanguageContextType>({
  locale: "en",
  setLocale: () => {},
  language: "en",
  setLanguage: () => {},
  t: getTranslation("en"),
});

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    if (typeof window === "undefined" || typeof localStorage === "undefined") return;
    try {
      const saved = localStorage.getItem("unitecare_locale") as Locale | null;
      if (saved && ["en", "hi", "bn"].includes(saved)) {
        setLocaleState(saved);
      }
    } catch {
      // Ignore localStorage errors
    }
  }, []);

  const setLocale = useCallback((newLocale: Locale) => {
    setLocaleState(newLocale);
    if (typeof document !== "undefined") {
      document.documentElement.lang = newLocale;
    }
    if (typeof window !== "undefined" && typeof localStorage !== "undefined") {
      try {
        localStorage.setItem("unitecare_locale", newLocale);
      } catch {
        // Ignore localStorage quota errors
      }
    }
  }, []);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = locale;
    }
  }, [locale]);

  const t = useMemo(() => getTranslation(locale), [locale]);

  const contextValue = useMemo(
    () => ({ locale, setLocale, language: locale, setLanguage: setLocale, t }),
    [locale, setLocale, t]
  );

  return (
    <LanguageContext.Provider value={contextValue}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  return useContext(LanguageContext);
}
