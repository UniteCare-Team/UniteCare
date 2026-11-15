"use client";

import React, { createContext, useContext, useState, useEffect } from "react";
import { Locale, getTranslation } from "@unitecare/api-client";

interface LanguageContextType {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  language: Locale;
  setLanguage: (locale: Locale) => void;
  t: ReturnType<typeof getTranslation>;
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
    const saved = localStorage.getItem("unitecare_locale") as Locale | null;
    if (saved && ["en", "hi", "bn"].includes(saved)) {
      setLocaleState(saved);
    }
  }, []);

  const setLocale = (newLocale: Locale) => {
    setLocaleState(newLocale);
    localStorage.setItem("unitecare_locale", newLocale);
  };

  const t = getTranslation(locale);

  return (
    <LanguageContext.Provider value={{ locale, setLocale, language: locale, setLanguage: setLocale, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  return useContext(LanguageContext);
}
