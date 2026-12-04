"use client";

import React, { createContext, useContext, useState, useEffect, useMemo, useCallback } from "react";
import { Locale, getTranslation } from "@unitecare/api-client";

interface LanguageContextType {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: ReturnType<typeof getTranslation>;
}

const LanguageContext = createContext<LanguageContextType>({
  locale: "en",
  setLocale: () => {},
  t: getTranslation("en"),
});

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    if (typeof window === "undefined" || typeof localStorage === "undefined") return;
    try {
      const saved = localStorage.getItem("unitecare_admin_locale") as Locale | null;
      if (saved && ["en", "hi", "bn"].includes(saved)) {
        setLocaleState(saved);
      }
    } catch {
      // Ignore storage access failures in restricted environments
    }
  }, []);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.lang = locale;
    }
  }, [locale]);

  const setLocale = useCallback((newLocale: Locale) => {
    setLocaleState(newLocale);
    if (typeof document !== "undefined") {
      document.documentElement.lang = newLocale;
    }
    if (typeof window !== "undefined" && typeof localStorage !== "undefined") {
      try {
        localStorage.setItem("unitecare_admin_locale", newLocale);
      } catch {
        // Ignore storage quota errors
      }
    }
  }, []);

  const t = useMemo(() => getTranslation(locale), [locale]);

  const value = useMemo(() => ({ locale, setLocale, t }), [locale, setLocale, t]);

  return (
    <LanguageContext.Provider value={value}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  return useContext(LanguageContext);
}
